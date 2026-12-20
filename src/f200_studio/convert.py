"""Convert version 1.0 folders to single files and export ordinary videos."""

import os
from pathlib import Path

import cv2

from .api import Frame, Sequence
from .recording import WORK_SUFFIX
from .storage import (
    FORMAT_VERSION,
    SHOT_EXTENSION,
    VIDEO_EXTENSION,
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


def _recording_entries(sequence):
    metadata = {
        key: value
        for key, value in sequence.metadata.items()
        if key not in ("files", "video_codec")
    }
    metadata.update(format_version=FORMAT_VERSION, kind="recording")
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


def export_video(source, destination, stream="rgb", progress=lambda percent: None):
    """Export one stream (rgb, ir, depth, or xyz) as an ordinary AVI video.

    The video uses the average captured frame rate, so its duration matches the
    recording.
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
