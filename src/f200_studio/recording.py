"""Recording support for the F200 desktop application."""

import csv
import shutil
import time
from datetime import datetime
from pathlib import Path

from .storage import (
    FORMAT_VERSION,
    STREAM_SUFFIXES,
    encode_image,
    frame_name,
    json_bytes,
    pack_recording,
)

WORK_SUFFIX = ".partial"


class RecordingWriter:
    """Write synchronized frames and combine them into one .f200video file.

    Frames go to a temporary folder next to the destination, so an interrupted
    recording can be recovered with ``convert_folder``. ``close`` creates the
    final file and removes that folder.
    """

    def __init__(
        self,
        output_path,
        frame_shape,
        fps,
        depth_scale,
        depth_intrinsics=None,
        camera_options=None,
        camera_name="Intel RealSense F200",
        color_alignment=None,
    ):
        self.output_path = Path(output_path)
        self.frame_shape = tuple(frame_shape[:2])
        self.fps = fps
        self.depth_scale = depth_scale
        self.depth_intrinsics = depth_intrinsics
        self.camera_options = camera_options or {}
        self.camera_name = camera_name
        self.color_alignment = color_alignment
        self.frames_written = 0
        self.duration_ms = 0.0
        self.created_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self._closed = False

        self.work_dir = self._create_work_dir(self.output_path)
        for stream in STREAM_SUFFIXES:
            (self.work_dir / stream).mkdir()
        self._write_metadata(complete=False)
        self.timestamps_file = (self.work_dir / "timestamps.csv").open(
            "w", newline="", encoding="utf-8"
        )
        self.timestamps = csv.writer(self.timestamps_file, lineterminator="\n")
        self.timestamps.writerow(("frame", "elapsed_ms"))
        self.timestamps_file.flush()
        self.started_at = time.perf_counter()

    @staticmethod
    def _create_work_dir(output_path):
        """Create a temporary folder without touching one left by a failure."""
        for number in range(1, 1000):
            suffix = WORK_SUFFIX if number == 1 else "{}{}".format(WORK_SUFFIX, number)
            candidate = output_path.with_name(output_path.name + suffix)
            try:
                candidate.mkdir()
            except FileExistsError:
                continue
            return candidate
        raise OSError("Could not create a temporary recording folder.")

    def write(self, rgb, infrared, depth, elapsed_ms=None):
        """Save the same frame index for every stream.

        ``elapsed_ms`` defaults to the time since the recording started.
        """
        if elapsed_ms is None:
            elapsed_ms = (time.perf_counter() - self.started_at) * 1000.0
        for stream, image in (("rgb", rgb), ("ir", infrared), ("depth", depth)):
            if image.shape[:2] != self.frame_shape:
                raise ValueError("A frame does not match the recording size.")
            path = self.work_dir / frame_name(stream, self.frames_written)
            path.write_bytes(encode_image(image, STREAM_SUFFIXES[stream]))
        self.timestamps.writerow((self.frames_written, "{:.3f}".format(elapsed_ms)))
        self.timestamps_file.flush()
        self.frames_written += 1
        self.duration_ms = elapsed_ms

    def _write_metadata(self, complete):
        height, width = self.frame_shape
        metadata = {
            "format_version": FORMAT_VERSION,
            "kind": "recording",
            "created_at": self.created_at,
            "complete": complete,
            "camera": self.camera_name,
            "width": width,
            "height": height,
            "fps": self.fps,
            "frames": self.frames_written,
            "depth_scale_m_per_unit": self.depth_scale,
            "depth_intrinsics": self.depth_intrinsics,
            "color_alignment": self.color_alignment,
            "camera_options": self.camera_options,
        }
        (self.work_dir / "recording.json").write_bytes(json_bytes(metadata))

    def discard(self):
        """Stop recording and delete the recorded frames."""
        self._closed = True
        self.timestamps_file.close()
        shutil.rmtree(self.work_dir, ignore_errors=True)

    def close(self, complete=True, output_path=None):
        """Create the recording file and return its path, or None without frames.

        ``complete`` records whether the session ended normally. ``output_path``
        replaces the path given when the recording started. If the file cannot
        be created, the temporary folder is kept.
        """
        if self._closed:
            return None
        self._closed = True
        if output_path is not None:
            self.output_path = Path(output_path)
        self.timestamps_file.close()
        if not self.frames_written:
            shutil.rmtree(self.work_dir, ignore_errors=True)
            return None
        try:
            self._write_metadata(complete=complete)
            pack_recording(self.work_dir, self.output_path)
        except (OSError, ValueError) as exc:
            raise OSError(
                "{}\n\nThe recorded frames are kept in:\n{}\nUse File > Import "
                "version 1.0 folders to create the recording file from them.".format(exc, self.work_dir)
            ) from exc
        shutil.rmtree(self.work_dir, ignore_errors=True)
        return self.output_path
