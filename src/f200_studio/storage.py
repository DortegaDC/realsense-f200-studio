"""Single-file storage for recordings (.f200video) and shots (.f200shot).

Both are ordinary ZIP files with another extension. Images are stored without
further compression because JPEG and PNG data is already compressed.

A recording contains recording.json, timestamps.csv, and one image per frame in
rgb/ (JPEG), ir/ (JPEG), and depth/ (lossless uint16 PNG). A shot contains
metadata.json and one PNG per stream.
"""

import csv
import io
import json
import os
import zipfile
import zlib
from pathlib import Path

import cv2
import numpy as np

from . import __version__

FORMAT_VERSION = 2
SOFTWARE = "F200 Studio {}".format(__version__)
VIDEO_EXTENSION = ".f200video"
SHOT_EXTENSION = ".f200shot"
JPEG_QUALITY = 90
STREAM_SUFFIXES = {"rgb": ".jpg", "ir": ".jpg", "depth": ".png"}


def frame_name(stream, index):
    """Return the path of one recorded image inside a recording."""
    return "{}/{:08d}{}".format(stream, index, STREAM_SUFFIXES[stream])


def encode_image(image, suffix):
    """Encode an image in memory, so any file path can be used to save it."""
    options = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY] if suffix == ".jpg" else []
    success, data = cv2.imencode(suffix, image, options)
    if not success:
        raise OSError("Could not encode an image as {}.".format(suffix))
    return data.tobytes()


def decode_image(data, mode, name):
    """Decode image bytes or raise an OSError naming the affected image."""
    image = cv2.imdecode(np.frombuffer(data, np.uint8), mode) if data else None
    if image is None:
        raise OSError("Could not read image: {}".format(name))
    return image


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8")


class Container:
    """Read named files from an F200 file or from a folder."""

    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self._zip = None
        self._names = frozenset()
        if self.path.is_dir():
            return
        if not self.path.is_file():
            raise FileNotFoundError("File not found: {}".format(self.path))
        try:
            self._zip = zipfile.ZipFile(self.path)
        except zipfile.BadZipFile as exc:
            raise ValueError(
                "{} is damaged or is not an F200 Studio file.".format(self.path.name)
            ) from exc
        self._names = frozenset(self._zip.namelist())

    @property
    def is_folder(self):
        return self._zip is None

    def local_path(self, name):
        """Return a path inside a folder, rejecting names that leave it."""
        path = (self.path / name).resolve()
        if self.path not in path.parents:
            raise ValueError("The metadata contains an invalid file path.")
        return path

    def has(self, name):
        if self.is_folder:
            return self.local_path(name).is_file()
        return name in self._names

    def read(self, name):
        if self.is_folder:
            return self.local_path(name).read_bytes()
        try:
            return self._zip.read(name)
        except KeyError as exc:
            raise OSError(
                "{} is missing from {}.".format(name, self.path.name)
            ) from exc
        except (zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
            raise OSError("Could not read {}: {}".format(name, exc)) from exc

    def read_metadata(self, name):
        metadata = json.loads(self.read(name).decode("utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("The metadata must be a JSON object.")
        return metadata

    def close(self):
        if self._zip is not None:
            self._zip.close()


def check_version(metadata):
    """Return a supported format version or raise a ValueError."""
    version = metadata.get("format_version", 1)
    if version in (1, FORMAT_VERSION):
        return version
    raise ValueError(
        "This file uses format {}, which this version of F200 Studio cannot "
        "open. A newer version may be required.".format(version)
    )


def write_archive(destination, entries):
    """Write (name, bytes) entries, replacing the destination only when complete."""
    destination = Path(destination)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_STORED) as archive:
            for name, data in entries:
                archive.writestr(name, data)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def save_shot(destination, images, metadata):
    """Save PNG images keyed by rgb, ir, xyz, or depth as one shot file."""
    files = {key: key + ".png" for key in images}
    metadata = {
        **metadata,
        "format_version": FORMAT_VERSION,
        "software": SOFTWARE,
        "kind": "shot",
        "files": files,
    }
    entries = [("metadata.json", json_bytes(metadata))]
    entries += [
        (files[key], encode_image(image, ".png")) for key, image in images.items()
    ]
    return write_archive(destination, entries)


def parse_timestamps(data):
    """Return {frame index: elapsed milliseconds} from timestamps.csv."""
    timestamps = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")):
        try:
            index = int(row["frame"])
            elapsed_ms = float(row["elapsed_ms"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("The recording timestamps are invalid.") from exc
        if index < 0 or not np.isfinite(elapsed_ms) or elapsed_ms < 0:
            raise ValueError("The recording timestamps are invalid.")
        timestamps[index] = elapsed_ms
    return timestamps


def pack_recording(work_dir, destination):
    """Create a recording file from the temporary folder used while recording.

    This also recovers a folder left by an interrupted recording: every frame
    with all of its images is kept.
    """
    work_dir = Path(work_dir)
    metadata = json.loads((work_dir / "recording.json").read_text(encoding="utf-8"))

    def is_complete(index):
        return all((work_dir / frame_name(s, index)).is_file() for s in STREAM_SUFFIXES)

    def is_readable(index):
        try:
            for stream in STREAM_SUFFIXES:
                path = work_dir / frame_name(stream, index)
                decode_image(path.read_bytes(), cv2.IMREAD_UNCHANGED, path)
        except OSError:
            return False
        return True

    frames = 0
    while is_complete(frames):
        frames += 1
    # A power cut can leave the last images empty or truncated.
    while frames and not is_readable(frames - 1):
        frames -= 1
    if not frames:
        raise ValueError("The recording contains no frames.")

    lines = (work_dir / "timestamps.csv").read_text(encoding="utf-8").splitlines()
    metadata["frames"] = frames
    metadata["software"] = SOFTWARE

    def entries():
        yield "recording.json", json_bytes(metadata)
        yield "timestamps.csv", "\n".join(lines[: frames + 1] + [""]).encode("utf-8")
        for index in range(frames):
            for stream in STREAM_SUFFIXES:
                name = frame_name(stream, index)
                yield name, (work_dir / name).read_bytes()

    return write_archive(destination, entries())
