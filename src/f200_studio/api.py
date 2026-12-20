"""Camera-free, OpenCV-style access to F200 recordings and saved shots."""

from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .camera import colorize_depth
from .color_alignment import ColorAlignment
from .contours import (
    DARK_COLOR,
    LIGHT_COLOR,
    contour_segments,
    draw_contours,
    draw_segments,
)
from .depth_view import DepthView
from .measure import Measurement, measure_extremes, measure_point
from .point_cloud import PointCloud, available_colorings, create_point_cloud
from .storage import (
    Container,
    check_version,
    decode_image,
    frame_name,
    parse_timestamps,
)
from .xyz import (
    pixel_rays,
    typical_intrinsics,
    validate_intrinsics,
    xyz_lab_image,
)


class Frame:
    """One image set from a recording or a saved shot.

    Construct a standalone frame with ``Frame("name.f200shot")``; shot folders
    from version 1.0 also work. Image getters
    return OpenCV-compatible NumPy arrays, or ``None`` when that stream is
    unavailable. RGB, XYZ, and depth previews use OpenCV's BGR channel order.
    Raw depth is returned unchanged as a uint16 array in camera units.
    """

    def __init__(self, path: str | Path) -> None:
        container = Container(path)
        try:
            self.path = container.path
            self._load(container)
        finally:
            container.close()

    def _load(self, container):
        if container.has("recording.json"):
            raise ValueError("This is a recording, not a shot. Open it with Sequence.")
        metadata = container.read_metadata("metadata.json")
        check_version(metadata)

        files = metadata.get("files", {})
        if not isinstance(files, dict):
            raise ValueError("Shot file list must be a JSON object.")
        self.metadata = metadata
        self._images = {
            "rgb": self._read_optional_image(
                container, files, ("rgb",), ("rgb.png",), cv2.IMREAD_COLOR
            ),
            "ir": self._read_optional_image(
                container, files, ("ir", "infrared"), ("ir.png", "infrared.png"),
                cv2.IMREAD_UNCHANGED,
            ),
            "xyz": self._read_optional_image(
                container, files, ("xyz",), ("xyz.png",), cv2.IMREAD_COLOR
            ),
            "depth_preview": self._read_optional_image(
                container, files,
                ("depth_preview",),
                ("depth_preview.png",),
                cv2.IMREAD_COLOR,
            ),
            "depth_raw": self._read_optional_image(
                container, files,
                ("depth", "depth_raw"),
                ("depth.png", "depth_raw.png"),
                cv2.IMREAD_UNCHANGED,
            ),
        }
        self._initialize_metadata()

    @staticmethod
    def _read_optional_image(container, files, keys, defaults, mode):
        filename = next((files[key] for key in keys if key in files), None)
        if filename is not None and not isinstance(filename, str):
            raise ValueError("Shot image file names must be strings.")
        for name in defaults if filename is None else (filename,):
            if container.has(name):
                return decode_image(container.read(name), mode, name)
        return None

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
        if self.color_alignment is not None and self.depth_intrinsics is None:
            raise ValueError("The color calibration needs the depth calibration.")
        self.index = self.metadata.get("frame_index")
        self.timestamp_ms = self.metadata.get("timestamp_ms")

        infrared = self._images["ir"]
        if infrared is not None and infrared.ndim == 3:
            self._images["ir"] = cv2.cvtColor(infrared, cv2.COLOR_BGR2GRAY)

        depth = self._images["depth_raw"]
        if depth is not None and (depth.dtype != np.uint16 or depth.ndim != 2):
            raise ValueError("Raw depth must be a single-channel uint16 image.")

    @classmethod
    def _from_images(cls, images, metadata, index=None, timestamp_ms=None):
        """Create a frame from images in memory instead of a shot file."""
        frame = cls.__new__(cls)
        frame.path = None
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

    def get_depth(self, view: DepthView | None = None) -> np.ndarray | None:
        """Return the colorized depth image, or ``None`` if unavailable.

        ``view`` selects the distances to see and their detail. It needs the raw
        depth, which only some old files lack.
        """
        if view is not None and self.can_measure:
            image = view.colorize(
                self._images["depth_raw"], self.depth_scale_m_per_unit
            )
            if view.contours:
                draw_contours(image, self._contour_segments(view), DARK_COLOR)
            return image
        preview = self._images["depth_preview"]
        if preview is not None:
            return preview

        depth = self._images["depth_raw"]
        scale = self.depth_scale_m_per_unit
        if depth is None or scale is None:
            return None
        return colorize_depth(depth, scale)

    def get_depth_data(self) -> np.ndarray | None:
        """Return original uint16 depth values in camera units, or ``None``.

        Multiply the returned array by ``depth_scale_m_per_unit`` to get meters.
        """
        return self._images["depth_raw"]

    @property
    def depth_rays(self) -> tuple[np.ndarray, np.ndarray]:
        """X and Y of every depth pixel at a distance of 1 forward from the camera.

        They are approximate when the file does not include the calibration.
        """
        return pixel_rays(
            self.depth_intrinsics or typical_intrinsics(self.width, self.height)
        )

    def _contour_segments(self, view):
        return contour_segments(
            self._images["depth_raw"], self.depth_scale_m_per_unit,
            view.contour_planes, *self.depth_rays,
        )

    @property
    def can_measure(self) -> bool:
        """Whether real distances can be calculated."""
        return self.has_depth_data and self.depth_scale_m_per_unit is not None

    def measure(self, x: int, y: int) -> Measurement | None:
        """Return the real distance at a pixel, or ``None`` without valid depth.

        Pixels are those of the infrared, depth, and XYZ images. Use
        ``measure_color`` for a pixel of the color image.
        """
        if not self.can_measure:
            return None
        return measure_point(
            self._images["depth_raw"], self.depth_scale_m_per_unit,
            self.depth_intrinsics, x, y,
        )

    def measure_extremes(self) -> tuple[Measurement | None, Measurement | None]:
        """Return the nearest and the farthest points with valid depth."""
        if not self.can_measure:
            return None, None
        return measure_extremes(
            self._images["depth_raw"], self.depth_scale_m_per_unit,
            self.depth_intrinsics,
        )

    @property
    def color_alignment(self) -> ColorAlignment | None:
        """Relation between color and depth pixels, if the file includes it."""
        data = self.metadata.get("color_alignment")
        return None if data is None else ColorAlignment(data)

    @property
    def can_measure_color(self) -> bool:
        """Whether points can also be measured in the color image."""
        return (
            self.can_measure
            and self.depth_intrinsics is not None
            and self.color_alignment is not None
        )

    def measure_color(self, x: int, y: int) -> Measurement | None:
        """Return the real distance at a pixel of the color image, or ``None``.

        ``x`` and ``y`` of the result are the matching pixel of the depth image.
        """
        if not self.can_measure_color:
            return None
        pixel = self.color_alignment.depth_position(
            x, y, self._images["depth_raw"], self.depth_scale_m_per_unit,
            self.depth_intrinsics,
        )
        return None if pixel is None else self.measure(*pixel)

    def color_position(self, measurement: Measurement) -> tuple[int, int] | None:
        """Return where a measured point is in the color image, if visible."""
        if not self.can_measure_color:
            return None
        return self.color_alignment.color_position(
            measurement.x, measurement.y, measurement.depth_mm / 1000.0,
            self.depth_intrinsics,
        )

    def draw_contours(
        self, stream: str = "rgb", view: DepthView | None = None
    ) -> np.ndarray | None:
        """Return the ``"rgb"`` or ``"ir"`` image with lines of equal distance.

        ``view`` contains the position, separation, and angles of the lines. The result
        is a BGR copy, or ``None`` when the frame lacks the image or the data to
        locate the distances in it, as in ``can_measure`` and ``can_measure_color``.
        """
        if stream not in ("rgb", "ir"):
            raise ValueError("Contours can be drawn over rgb or ir.")
        image = self._images[stream]
        in_color = stream == "rgb"
        if image is None or not (self.can_measure_color if in_color else self.can_measure):
            return None
        segments = self._contour_segments(view or DepthView())
        if not in_color:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            draw_contours(image, segments, LIGHT_COLOR)
            return image
        image = image.copy()
        ray_x, ray_y = map(segments.interpolate, self.depth_rays)
        x, y = self.color_alignment.project(ray_x, ray_y, segments.depth_mm / 1000.0)
        draw_segments(image, x, y, segments.is_main, LIGHT_COLOR)
        return image

    @property
    def point_cloud_colorings(self) -> tuple[str, ...]:
        """Colorings that ``get_point_cloud`` accepts; empty without raw depth."""
        return available_colorings(self)

    def get_point_cloud(
        self, coloring: str = "plain", view: DepthView | None = None, step: int = 1
    ) -> PointCloud | None:
        """Return the 3D points in millimeters, or ``None`` without raw depth.

        ``coloring`` is ``"plain"``, ``"image"`` (color camera), ``"infrared"``,
        ``"distance"``, or ``"xyz"`` (a color for each position, as in ``get_xyz``).
        ``view`` selects the distances to include, and ``step`` uses one of every few
        pixels. Without the camera calibration, the shape is
        only approximate.
        """
        if not self.can_measure:
            return None
        return create_point_cloud(self, coloring, view, step)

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
    """Read an F200 recording without a camera or RealSense SDK.

    Open a file with ``Sequence("name.f200video")``; recording folders from
    version 1.0 also work.

    ``get_frame`` uses zero-based indexing. ``read`` returns
    ``(success, Frame | None)`` and advances to the next frame, matching the
    familiar OpenCV ``VideoCapture.read`` pattern.
    """

    def __init__(self, path: str | Path) -> None:
        self._closed = False
        self._captures = {}
        self._container = Container(path)
        self.path = self._container.path
        try:
            self._load()
        except BaseException:
            self.close()
            raise

    def _load(self):
        container = self._container
        if container.has("metadata.json"):
            raise ValueError("This is a shot, not a recording. Open it with Frame.")
        metadata = container.read_metadata("recording.json")
        self._version = check_version(metadata)
        if self._version == 1:
            if not container.is_folder:
                raise ValueError("Extract this 1.0 recording to a folder to open it.")
            if not metadata.get("complete"):
                raise ValueError("This folder does not contain a completed recording.")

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

        if metadata.get("color_alignment") is not None:
            ColorAlignment(metadata["color_alignment"])  # Reject damaged data.
        metadata["depth_intrinsics"] = self.depth_intrinsics
        metadata["depth_scale_m_per_unit"] = self.depth_scale_m_per_unit
        self.metadata = metadata
        self._position = 0
        self._timestamps = {}
        if self._version == 1:
            self._load_version_1(metadata.get("files"))
        elif container.has("timestamps.csv"):
            self._timestamps = parse_timestamps(container.read("timestamps.csv"))

    def _load_version_1(self, files):
        """Open the separate videos used by version 1.0 recording folders."""
        required_files = ("rgb", "infrared", "depth_preview", "depth_raw")
        if not isinstance(files, dict) or not all(
            isinstance(files.get(key), str) for key in required_files
        ):
            raise ValueError("The recording file list is invalid.")
        self._depth_directory = self._container.local_path(files["depth_raw"])
        if not self._depth_directory.is_dir():
            raise OSError("The raw depth folder is missing.")

        timestamps_file = files.get("timestamps")
        if timestamps_file is not None:
            if not isinstance(timestamps_file, str):
                raise ValueError("The timestamps file name must be a string.")
            if self._container.has(timestamps_file):
                self._timestamps = parse_timestamps(
                    self._container.read(timestamps_file)
                )

        for stream, key in (
            ("rgb", "rgb"),
            ("ir", "infrared"),
            ("depth_preview", "depth_preview"),
        ):
            path = self._container.local_path(files[key])
            if not path.is_file():
                raise OSError("Recording video is missing: {}".format(path))
            capture = cv2.VideoCapture(str(path))
            self._captures[stream] = capture
            if not capture.isOpened():
                raise OSError("Could not open recording video: {}".format(path))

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
    def timestamps_ms(self) -> dict[int, float]:
        """Capture time of each frame, in milliseconds from the start."""
        return dict(self._timestamps)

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

        if self._version == 1:
            images = self._read_version_1(index)
        else:
            images = {
                stream: self._read_image(frame_name(stream, index), mode)
                for stream, mode in (
                    ("rgb", cv2.IMREAD_COLOR),
                    ("ir", cv2.IMREAD_GRAYSCALE),
                    ("depth", cv2.IMREAD_UNCHANGED),
                )
            }
            images["depth_raw"] = images.pop("depth")
            images["depth_preview"] = None
        images["xyz"] = None

        depth = images["depth_raw"]
        if depth is not None and (depth.dtype != np.uint16 or depth.ndim != 2):
            raise ValueError("Raw depth must be a single-channel uint16 image.")
        if any(
            image is not None and image.shape[:2] != (self.height, self.width)
            for image in images.values()
        ):
            raise ValueError("An image does not match the recording size.")
        return Frame._from_images(
            images, self.metadata, index, self._timestamps.get(index)
        )

    def _read_image(self, name, mode):
        return decode_image(self._container.read(name), mode, name)

    def _read_version_1(self, index):
        infrared = self._read_video("ir", index)
        if infrared.ndim == 3:
            infrared = cv2.cvtColor(infrared, cv2.COLOR_BGR2GRAY)
        depth = None
        path = self._depth_directory / "frame_{:08d}.png".format(index)
        if path.is_file():
            depth = decode_image(path.read_bytes(), cv2.IMREAD_UNCHANGED, path)
        return {
            "rgb": self._read_video("rgb", index),
            "ir": infrared,
            "depth_raw": depth,
            # The preview is calculated from the raw depth when available.
            "depth_preview": (
                self._read_video("depth_preview", index) if depth is None else None
            ),
        }

    def _read_video(self, stream, index):
        capture = self._captures[stream]
        # Seeking is much slower than reading the next frame in order.
        if round(capture.get(cv2.CAP_PROP_POS_FRAMES)) != index:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        success, frame = capture.read()
        if not success or frame is None:
            raise OSError(
                "Could not read frame {} from the {} stream.".format(index, stream)
            )
        return frame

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
        """Release the recording file. Safe to call more than once."""
        if self._closed:
            return
        for capture in self._captures.values():
            capture.release()
        self._captures.clear()
        self._container.close()
        self._closed = True

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        _ = (exc_type, exc_value, traceback)
        self.close()


def open_file(path: str | Path) -> Frame | Sequence:
    """Open a shot or a recording, whichever the file contains.

    Return a ``Frame`` for a shot and a ``Sequence`` for a recording.
    """
    container = Container(path)
    try:
        if container.has("recording.json"):
            kind = Sequence
        elif container.has("metadata.json"):
            kind = Frame
        else:
            raise ValueError(
                "{} is damaged or is not an F200 Studio file.".format(
                    container.path.name
                )
            )
    finally:
        container.close()
    return kind(path)
