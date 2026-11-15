"""Camera-free, OpenCV-style access to F200 recordings and saved shots."""

import csv
import json
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .xyz import validate_intrinsics, xyz_lab_image


class Frame:
    """One image set from a recording or a saved Shot folder.

    Construct a standalone frame with ``Frame(path_to_shot)``. Image getters
    return OpenCV-compatible NumPy arrays, or ``None`` when that stream is
    unavailable. RGB, XYZ, and depth previews use OpenCV's BGR channel order.
    Raw depth is returned unchanged as a uint16 array in camera units.
    """

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory).expanduser().resolve()
        metadata_path = self.directory / "metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("Shot metadata must be a JSON object.")

        files = metadata.get("files", {})
        if not isinstance(files, dict):
            raise ValueError("Shot file list must be a JSON object.")
        self.metadata = metadata
        self._images = {
            "rgb": self._read_optional_image(
                files, ("rgb",), ("rgb.png",), cv2.IMREAD_COLOR
            ),
            "ir": self._read_optional_image(
                files, ("ir", "infrared"), ("ir.png", "infrared.png"),
                cv2.IMREAD_UNCHANGED,
            ),
            "xyz": self._read_optional_image(
                files, ("xyz",), ("xyz.png",), cv2.IMREAD_COLOR
            ),
            "depth_preview": self._read_optional_image(
                files,
                ("depth_preview",),
                ("depth_preview.png",),
                cv2.IMREAD_COLOR,
            ),
            "depth_raw": self._read_optional_image(
                files,
                ("depth", "depth_raw"),
                ("depth.png", "depth_raw.png"),
                cv2.IMREAD_UNCHANGED,
            ),
        }
        self._initialize_metadata()

    def _read_optional_image(self, files, keys, defaults, mode):
        filename = next((files[key] for key in keys if key in files), None)
        if filename is not None:
            if not isinstance(filename, str):
                raise ValueError("Shot image file names must be strings.")
            candidates = [self._local_path(filename)]
        else:
            candidates = [
                self.directory / name
                for name in defaults
                if (self.directory / name).is_file()
            ]

        for path in candidates:
            if not path.is_file():
                continue
            image = cv2.imread(str(path), mode)
            if image is None:
                raise OSError("Could not read image: {}".format(path))
            return image
        return None

    def _local_path(self, relative_path):
        path = (self.directory / relative_path).resolve()
        if self.directory not in path.parents:
            raise ValueError("Shot contains an invalid file path.")
        return path

    def _initialize_metadata(self):
        depth_scale = self.metadata.get("depth_scale_m_per_unit")
        if depth_scale is not None:
            depth_scale = float(depth_scale)
            if not np.isfinite(depth_scale) or depth_scale <= 0:
                raise ValueError("Depth scale must be a positive number.")
        self.depth_scale_m_per_unit = depth_scale

        intrinsics = self.metadata.get("depth_intrinsics")
        self.depth_intrinsics = (
            validate_intrinsics(intrinsics) if intrinsics is not None else None
        )

        image_sizes = [
            (image.shape[1], image.shape[0])
            for image in self._images.values()
            if image is not None
        ]
        width = self.metadata.get("width")
        height = self.metadata.get("height")
        if width is None or height is None:
            if not image_sizes:
                raise ValueError("Shot metadata and images do not contain a frame size.")
            width, height = image_sizes[0]
        self.width = int(width)
        self.height = int(height)
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Frame dimensions must be positive.")
        if any(size != (self.width, self.height) for size in image_sizes):
            raise ValueError("Shot images do not have matching dimensions.")
        if self.depth_intrinsics is not None and (
            self.depth_intrinsics["width"],
            self.depth_intrinsics["height"],
        ) != (self.width, self.height):
            raise ValueError("Depth calibration does not match the frame size.")
        self.index = self.metadata.get("frame_index")
        self.timestamp_ms = self.metadata.get("timestamp_ms")

        infrared = self._images["ir"]
        if infrared is not None and infrared.ndim == 3:
            self._images["ir"] = cv2.cvtColor(infrared, cv2.COLOR_BGR2GRAY)

        depth = self._images["depth_raw"]
        if depth is not None and (depth.dtype != np.uint16 or depth.ndim != 2):
            raise ValueError("Raw depth must be a single-channel uint16 image.")

    @classmethod
    def _from_sequence(
        cls, images, metadata, index, timestamp_ms=None
    ):
        frame = cls.__new__(cls)
        frame.directory = None
        frame.metadata = metadata
        frame._images = images
        frame.depth_scale_m_per_unit = metadata.get("depth_scale_m_per_unit")
        frame.depth_intrinsics = metadata.get("depth_intrinsics")
        frame.width = int(metadata["width"])
        frame.height = int(metadata["height"])
        frame.index = index
        frame.timestamp_ms = timestamp_ms
        return frame

    @property
    def size(self) -> tuple[int, int]:
        """Frame size as ``(width, height)``."""
        return self.width, self.height

    @property
    def has_rgb(self) -> bool:
        return self._images["rgb"] is not None

    @property
    def has_ir(self) -> bool:
        return self._images["ir"] is not None

    @property
    def has_depth(self) -> bool:
        return (
            self._images["depth_raw"] is not None
            or self._images["depth_preview"] is not None
        )

    @property
    def has_depth_data(self) -> bool:
        """Whether the original uint16 depth measurements are available."""
        return self._images["depth_raw"] is not None

    @property
    def has_xyz(self) -> bool:
        return self._images["xyz"] is not None or (
            self.has_depth_data
            and self.depth_intrinsics is not None
            and self.depth_scale_m_per_unit is not None
        )

    def get_rgb(self) -> np.ndarray | None:
        """Return the RGB frame as an OpenCV BGR image, or ``None``."""
        return self._images["rgb"]

    def get_ir(self) -> np.ndarray | None:
        """Return the infrared frame as a grayscale OpenCV image, or ``None``."""
        return self._images["ir"]

    def get_depth(self) -> np.ndarray | None:
        """Return the colorized depth image, or ``None`` if unavailable."""
        preview = self._images["depth_preview"]
        if preview is not None:
            return preview

        depth = self._images["depth_raw"]
        scale = self.depth_scale_m_per_unit
        if depth is None or scale is None:
            return None
        depth_mm = depth.astype(np.float32) * scale * 1000.0
        depth_8bit = np.clip(depth_mm * (255.0 / 4000.0), 0, 255).astype(
            np.uint8
        )
        preview = cv2.applyColorMap(depth_8bit, cv2.COLORMAP_JET)
        preview[depth == 0] = 0
        return preview

    def get_depth_data(self) -> np.ndarray | None:
        """Return original uint16 depth values in camera units, or ``None``.

        Multiply the returned array by ``depth_scale_m_per_unit`` to get meters.
        """
        return self._images["depth_raw"]

    def get_xyz(self) -> np.ndarray | None:
        """Return the saved or reconstructed XYZ-to-Lab image, or ``None``."""
        image = self._images["xyz"]
        if image is None and self.has_xyz:
            image = xyz_lab_image(
                self._images["depth_raw"],
                self.depth_scale_m_per_unit,
                self.depth_intrinsics,
            )
            self._images["xyz"] = image
        return image


class Sequence:
    """Read an F200 recording folder without a camera or RealSense SDK.

    ``get_frame`` uses zero-based indexing. ``read`` returns
    ``(success, Frame | None)`` and advances to the next frame, matching the
    familiar OpenCV ``VideoCapture.read`` pattern.
    """

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory).expanduser().resolve()
        metadata_path = self.directory / "recording.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict) or not metadata.get("complete"):
            raise ValueError("This folder does not contain a completed recording.")
        if metadata.get("format_version") != 1:
            raise ValueError("This recording format is not supported.")

        self.frame_count = self._positive_int(metadata, "frames")
        self.width = self._positive_int(metadata, "width")
        self.height = self._positive_int(metadata, "height")
        self.fps = self._positive_float(metadata, "fps")
        self.depth_scale_m_per_unit = self._optional_positive_float(
            metadata, "depth_scale_m_per_unit"
        )

        raw_intrinsics = metadata.get("depth_intrinsics")
        self.depth_intrinsics = (
            validate_intrinsics(raw_intrinsics)
            if raw_intrinsics is not None
            else None
        )
        if self.depth_intrinsics is not None and (
            self.depth_intrinsics["width"],
            self.depth_intrinsics["height"],
        ) != (self.width, self.height):
            raise ValueError("Depth calibration does not match the recording size.")

        metadata["depth_intrinsics"] = self.depth_intrinsics
        metadata["depth_scale_m_per_unit"] = self.depth_scale_m_per_unit
        files = metadata.get("files")
        required_files = ("rgb", "infrared", "depth_preview", "depth_raw")
        if not isinstance(files, dict) or not all(
            isinstance(files.get(key), str) for key in required_files
        ):
            raise ValueError("The recording file list is invalid.")

        self.metadata = metadata
        self._position = 0
        self._closed = False
        self._captures = {}
        self._depth_directory = self._local_path(files["depth_raw"])
        self._timestamps = {}
        timestamps_file = files.get("timestamps")
        if timestamps_file is not None:
            if not isinstance(timestamps_file, str):
                raise ValueError("The timestamps file name must be a string.")
            path = self._local_path(timestamps_file)
            if path.is_file():
                self._timestamps = self._read_timestamps(path)

        try:
            for stream, key in (
                ("rgb", "rgb"),
                ("ir", "infrared"),
                ("depth_preview", "depth_preview"),
            ):
                path = self._local_path(files[key])
                if not path.is_file():
                    raise OSError("Recording video is missing: {}".format(path))
                capture = cv2.VideoCapture(str(path))
                if not capture.isOpened():
                    capture.release()
                    raise OSError("Could not open recording video: {}".format(path))
                self._captures[stream] = capture

            if not self._depth_directory.is_dir():
                raise OSError("The raw depth folder is missing.")
        except (OSError, ValueError, cv2.error):
            self.close()
            raise

    def _local_path(self, relative_path):
        path = (self.directory / relative_path).resolve()
        if self.directory not in path.parents:
            raise ValueError("Recording contains an invalid file path.")
        return path

    @staticmethod
    def _positive_int(metadata, key):
        value = metadata.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("{} must be a positive integer.".format(key))
        return value

    @staticmethod
    def _positive_float(metadata, key):
        value = metadata.get(key)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not np.isfinite(value)
            or value <= 0
        ):
            raise ValueError("{} must be a positive number.".format(key))
        return float(value)

    @classmethod
    def _optional_positive_float(cls, metadata, key):
        if metadata.get(key) is None:
            return None
        return cls._positive_float(metadata, key)

    @property
    def size(self) -> tuple[int, int]:
        """Frame size as ``(width, height)``."""
        return self.width, self.height

    @property
    def position(self) -> int:
        """Index of the next frame returned by ``read``."""
        return self._position

    @property
    def is_open(self) -> bool:
        return not self._closed

    def get_frame(self, index: int) -> Frame | None:
        """Return a zero-based frame, or ``None`` when the index is out of range."""
        self._ensure_open()
        if not isinstance(index, int) or index < 0 or index >= self.frame_count:
            return None

        rgb = self._read_video("rgb", index)
        infrared = self._read_video("ir", index)
        if infrared.ndim == 3:
            infrared = cv2.cvtColor(infrared, cv2.COLOR_BGR2GRAY)
        depth_preview = self._read_video("depth_preview", index)

        depth_path = self._depth_directory / "frame_{:08d}.png".format(index)
        depth = None
        if depth_path.is_file():
            depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
            if depth is None:
                raise OSError("Could not read raw depth: {}".format(depth_path))
            if depth.dtype != np.uint16 or depth.ndim != 2:
                raise ValueError("Raw depth must be a single-channel uint16 image.")
            if depth.shape != (self.height, self.width):
                raise ValueError("Raw depth does not match the recording size.")

        images = {
            "rgb": rgb,
            "ir": infrared,
            "depth_preview": depth_preview,
            "depth_raw": depth,
            "xyz": None,
        }
        return Frame._from_sequence(
            images, self.metadata, index, self._timestamps.get(index)
        )

    def _read_video(self, stream, index):
        capture = self._captures[stream]
        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        success, frame = capture.read()
        if not success or frame is None:
            raise OSError(
                "Could not read frame {} from the {} stream.".format(index, stream)
            )
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            raise ValueError("A video frame does not match the recording size.")
        return frame

    @staticmethod
    def _read_timestamps(path):
        timestamps = {}
        with path.open("r", newline="", encoding="utf-8") as timestamps_file:
            for row in csv.DictReader(timestamps_file):
                try:
                    index = int(row["frame"])
                    elapsed_ms = float(row["elapsed_ms"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError("The recording timestamps are invalid.") from exc
                if index < 0 or not np.isfinite(elapsed_ms) or elapsed_ms < 0:
                    raise ValueError("The recording timestamps are invalid.")
                timestamps[index] = elapsed_ms
        return timestamps

    def read(self) -> tuple[bool, Frame | None]:
        """Return ``(success, frame)`` and advance the sequential read position."""
        self._ensure_open()
        if self._position >= self.frame_count:
            return False, None
        frame = self.get_frame(self._position)
        if frame is None:
            return False, None
        self._position += 1
        return True, frame

    def seek(self, index: int) -> bool:
        """Set the next ``read`` position; return False for an invalid index."""
        self._ensure_open()
        if not isinstance(index, int) or index < 0 or index > self.frame_count:
            return False
        self._position = index
        return True

    def __iter__(self) -> Iterator[Frame]:
        self.seek(0)
        return self

    def __next__(self) -> Frame:
        success, frame = self.read()
        if not success:
            raise StopIteration
        return frame

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError("The sequence is closed.")

    def close(self) -> None:
        """Release OpenCV video handles. Safe to call more than once."""
        if self._closed:
            return
        for capture in self._captures.values():
            capture.release()
        self._captures.clear()
        self._closed = True

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        _ = (exc_type, exc_value, traceback)
        self.close()
