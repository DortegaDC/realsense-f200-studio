"""Recording support for the F200 desktop application."""

import csv
import json
import time
from datetime import datetime
from pathlib import Path

from .camera import colorize_depth


class RecordingWriter:
    """Write synchronized videos and lossless raw depth frames."""

    def __init__(
        self,
        output_dir,
        frame_shape,
        fps,
        depth_scale,
        depth_intrinsics=None,
        camera_options=None,
        folder_name=None,
        camera_name="Intel RealSense F200",
    ):
        import cv2

        self.cv2 = cv2
        self.output_dir = self._create_output_dir(Path(output_dir), folder_name)
        height, width = frame_shape[:2]
        self.frame_size = (width, height)
        self.fps = fps
        self.depth_scale = depth_scale
        self.depth_intrinsics = depth_intrinsics
        self.camera_options = camera_options or {}
        self.camera_name = camera_name
        self.frames_written = 0
        self.started_at = time.perf_counter()
        self._closed = False
        self.video_writers = {}
        self.timestamps_file = None
        self.created_at = datetime.now().astimezone().isoformat(timespec="seconds")

        try:
            self.depth_dir = self.output_dir / "depth_raw"
            self.depth_dir.mkdir()
            fourcc = cv2.VideoWriter_fourcc(*"MJPG")
            for name in ("rgb", "infrared", "depth_preview"):
                path = str(self.output_dir / (name + ".avi"))
                writer = cv2.VideoWriter(path, fourcc, fps, self.frame_size, True)
                if not writer.isOpened():
                    writer.release()
                    raise OSError("Could not create video: {}".format(path))
                self.video_writers[name] = writer

            self.timestamps_file = (self.output_dir / "timestamps.csv").open(
                "w", newline="", encoding="utf-8"
            )
            self.timestamps = csv.writer(self.timestamps_file)
            self.timestamps.writerow(("frame", "elapsed_ms", "depth_file"))
            self._write_metadata(complete=False)
        except (OSError, cv2.error):
            for writer in self.video_writers.values():
                writer.release()
            if self.timestamps_file is not None:
                self.timestamps_file.close()
            raise

    @staticmethod
    def _create_output_dir(output_dir, folder_name=None):
        """Create a new recording folder without overwriting existing data."""
        output_dir.mkdir(parents=True, exist_ok=True)
        if folder_name is not None:
            if (
                not folder_name
                or folder_name in (".", "..")
                or Path(folder_name).name != folder_name
            ):
                raise ValueError("The recording folder name is not valid.")
            candidate = output_dir / folder_name
            candidate.mkdir()
            return candidate

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for suffix in range(1000):
            name = "f200_{}".format(timestamp)
            if suffix:
                name += "_{}".format(suffix)
            candidate = output_dir / name
            try:
                candidate.mkdir()
            except FileExistsError:
                continue
            return candidate
        raise OSError("Could not create a new folder in {}.".format(output_dir))

    def write(self, rgb, infrared, depth, elapsed_ms=None):
        """Save the same frame index for every stream."""
        cv2 = self.cv2
        frame_name = "frame_{:08d}.png".format(self.frames_written)
        depth_path = self.depth_dir / frame_name
        if elapsed_ms is None:
            elapsed_ms = (time.perf_counter() - self.started_at) * 1000.0
        if not cv2.imwrite(str(depth_path), depth):
            raise OSError("Could not save raw depth: {}".format(depth_path))

        infrared_bgr = cv2.cvtColor(infrared, cv2.COLOR_GRAY2BGR)
        depth_preview = colorize_depth(depth, self.depth_scale)
        self.video_writers["rgb"].write(rgb)
        self.video_writers["infrared"].write(infrared_bgr)
        self.video_writers["depth_preview"].write(depth_preview)

        self.timestamps.writerow(
            (self.frames_written, "{:.3f}".format(elapsed_ms), frame_name)
        )
        self.timestamps_file.flush()
        self.frames_written += 1

    def _write_metadata(self, complete):
        metadata = {
            "format_version": 1,
            "created_at": self.created_at,
            "complete": complete,
            "camera": self.camera_name,
            "width": self.frame_size[0],
            "height": self.frame_size[1],
            "fps": self.fps,
            "frames": self.frames_written,
            "depth_scale_m_per_unit": self.depth_scale,
            "depth_intrinsics": self.depth_intrinsics,
            "camera_options": self.camera_options,
            "video_codec": "MJPG",
            "files": {
                "rgb": "rgb.avi",
                "infrared": "infrared.avi",
                "depth_preview": "depth_preview.avi",
                "depth_raw": "depth_raw",
                "timestamps": "timestamps.csv",
            },
        }
        temporary_path = self.output_dir / "recording.json.tmp"
        metadata_path = self.output_dir / "recording.json"
        temporary_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(metadata_path)

    def close(self, complete=True):
        """Close all output files and record whether the session completed."""
        if self._closed:
            return
        self._closed = True
        for writer in self.video_writers.values():
            writer.release()
        if self.timestamps_file is not None:
            self.timestamps_file.close()
        self._write_metadata(complete=complete)
