"""Import version 1.0 folders as single files and export ordinary videos."""

import os
from dataclasses import dataclass, field
from pathlib import Path

import cv2

from .api import Frame, Sequence
from .recording import WORK_SUFFIX
from .storage import (
    FORMAT_VERSION,
    SOFTWARE,
    SHOT_EXTENSION,
    VIDEO_EXTENSION,
    Container,
    frame_name,
    json_bytes,
    pack_recording,
    save_shot,
    write_archive,
)

EXPORT_STREAMS = {
    "rgb": Frame.get_rgb,
    "ir": Frame.get_ir,
    "depth": Frame.get_depth,
    "xyz": Frame.get_xyz,
}


def converted_path(folder):
    """Return the default file path for a folder that will be converted."""
    folder = Path(folder).resolve()
    if (folder / "recording.json").is_file():
        extension = VIDEO_EXTENSION
    elif (folder / "metadata.json").is_file():
        extension = SHOT_EXTENSION
    else:
        raise ValueError("This folder does not contain an F200 recording or shot.")
    name = folder.name
    if WORK_SUFFIX in name:
        name = name[: name.rindex(WORK_SUFFIX)]
    if not name.lower().endswith(extension):
        name += extension
    return folder.with_name(name)


def convert_folder(folder, destination=None):
    """Convert a 1.0 recording or shot folder to a single file.

    It also recovers the ``.partial`` folder of an interrupted recording. The
    folder is not modified or deleted. Without ``destination``, the file is
    created next to the folder and an existing file is never replaced.
    """
    folder = Path(folder).resolve()
    default = converted_path(folder)
    if destination is None:
        destination = default
        if destination.exists():
            raise FileExistsError("The file already exists: {}".format(destination))

    if default.suffix == SHOT_EXTENSION:
        frame = Frame(folder)
        images = {
            key: image
            for key, image in (
                ("rgb", frame.get_rgb()),
                ("ir", frame.get_ir()),
                ("xyz", frame.get_xyz()),
                ("depth", frame.get_depth_data()),
            )
            if image is not None
        }
        metadata = {**frame.metadata, "width": frame.width, "height": frame.height}
        return save_shot(destination, images, metadata)

    if (folder / "rgb").is_dir():
        return pack_recording(folder, destination)
    with Sequence(folder) as sequence:
        return write_archive(destination, _recording_entries(sequence))


@dataclass
class ImportResult:
    """Outcome of ``import_folders``."""

    imported: list[Path] = field(default_factory=list)
    already_imported: list[Path] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)


def find_folders(source):
    """Return every recording or shot folder in ``source``, or itself."""
    found = []
    for directory, subfolders, files in os.walk(source):
        if "recording.json" in files or "metadata.json" in files:
            found.append(Path(directory))
            subfolders.clear()
        subfolders.sort()
    return found


def _identity(path, extension):
    """Return the values that identify one recording or shot."""
    container = Container(path)
    try:
        metadata = container.read_metadata(
            "recording.json" if extension == VIDEO_EXTENSION else "metadata.json"
        )
    finally:
        container.close()
    return metadata.get("created_at"), metadata.get("frame_index")


def _import_destination(folder, destination_dir):
    """Return (path, whether this folder was already imported there)."""
    default = converted_path(folder)
    identity = _identity(folder, default.suffix)
    path = destination_dir / default.name
    number = 2
    while path.exists():
        try:
            if _identity(path, default.suffix) == identity:
                return path, True
        except (OSError, ValueError):
            pass  # Another file uses this name; keep it.
        path = destination_dir / "{} ({}){}".format(
            default.stem, number, default.suffix
        )
        number += 1
    return path, False


def import_folders(source, destination_dir, progress=lambda done, total: None):
    """Import every 1.0 recording and shot found in ``source``.

    ``source`` can be one of those folders or any folder that contains them. The
    originals are not changed, existing files are never replaced, and folders
    that were already imported are skipped.
    """
    destination_dir = Path(destination_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    result = ImportResult()
    folders = find_folders(source)
    for done, folder in enumerate(folders):
        progress(done, len(folders))
        try:
            path, exists = _import_destination(folder, destination_dir)
            if exists:
                result.already_imported.append(path)
            else:
                result.imported.append(convert_folder(folder, path))
        except (KeyError, OSError, ValueError, cv2.error) as exc:
            result.failed.append((folder, str(exc)))
    return result


def _recording_entries(sequence):
    metadata = {
        key: value
        for key, value in sequence.metadata.items()
        if key not in ("files", "video_codec")
    }
    metadata.update(
        format_version=FORMAT_VERSION, software=SOFTWARE, kind="recording"
    )
    files = sequence.metadata["files"]
    yield "recording.json", json_bytes(metadata)

    lines = ["frame,elapsed_ms"]
    lines += [
        "{},{:.3f}".format(index, elapsed_ms)
        for index, elapsed_ms in sorted(sequence.timestamps_ms.items())
    ]
    yield "timestamps.csv", "\n".join(lines + [""]).encode("utf-8")

    for stream, key in (("rgb", "rgb"), ("ir", "infrared")):
        images = _read_jpeg_packets(sequence.path / files[key], sequence.frame_count)
        for index, data in enumerate(images):
            yield frame_name(stream, index), data
    for index in range(sequence.frame_count):
        path = sequence.path / files["depth_raw"] / "frame_{:08d}.png".format(index)
        yield frame_name("depth", index), path.read_bytes()


def _read_jpeg_packets(path, count):
    """Yield the JPEG images stored in a 1.0 video without recompressing them."""
    capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        capture.set(cv2.CAP_PROP_FORMAT, -1)
        for index in range(count):
            success, packet = capture.read()
            data = packet.tobytes() if success and packet is not None else b""
            if not data.startswith(b"\xff\xd8"):
                raise OSError("Could not read frame {} from {}.".format(index, path))
            yield data
    finally:
        capture.release()


def export_video(
    source, destination, stream="rgb", progress=lambda percent: None, depth_view=None
):
    """Export one stream (rgb, ir, depth, or xyz) as an ordinary AVI video.

    The video uses the average captured frame rate, so its duration matches the
    recording. ``depth_view`` is a ``DepthView`` with the distances to show in the
    depth stream, and the contour lines to add to rgb, ir, or depth.
    """
    if stream not in EXPORT_STREAMS:
        raise ValueError("Unknown stream: {}".format(stream))
    destination = Path(destination)
    temporary = destination.with_name(destination.name + ".tmp.avi")
    with Sequence(source) as sequence:
        times = sequence.timestamps_ms
        last = sequence.frame_count - 1
        elapsed_ms = times.get(last, 0) - times.get(0, 0)
        fps = last * 1000.0 / elapsed_ms if elapsed_ms > 0 else sequence.fps
        writer = cv2.VideoWriter(
            str(temporary), cv2.VideoWriter_fourcc(*"MJPG"), fps, sequence.size, True
        )
        try:
            if not writer.isOpened():
                raise OSError("Could not create video: {}".format(destination))
            for frame in sequence:
                if stream == "depth":
                    image = frame.get_depth(depth_view)
                else:
                    image = None
                    if stream != "xyz" and depth_view and depth_view.contours:
                        image = frame.draw_contours(stream, depth_view)
                    if image is None:
                        image = EXPORT_STREAMS[stream](frame)
                if image is None:
                    raise ValueError(
                        "{} is not available in this recording.".format(stream.upper())
                    )
                if image.ndim == 2:
                    image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
                writer.write(image)
                progress((frame.index + 1) * 100 // sequence.frame_count)
            writer.release()
            os.replace(temporary, destination)
        finally:
            writer.release()
            temporary.unlink(missing_ok=True)
    return destination
