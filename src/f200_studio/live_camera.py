"""Access to a connected F200: images and settings, without any interface.

The camera library is loaded when a ``LiveCamera`` is created, so everything
else in the application works without the driver or the camera.
"""

import math
import os
from dataclasses import dataclass
from pathlib import Path

import cv2

from .api import Frame
from .camera import configure_legacy_realsense
from .camera_settings import CAMERA_SETTINGS, DEPTH, SETTINGS_BY_KEY
from .color_alignment import ColorAlignment, serialize_alignment
from .xyz import serialize_intrinsics

WIDTH, HEIGHT, FPS = 640, 480, 30


class CameraError(Exception):
    """The camera did not respond as expected."""


class CameraSupportError(CameraError):
    """The camera library could not be loaded on this computer."""


@dataclass
class SettingState:
    """Range and current value of one setting in the connected camera."""

    option: int  # Number used by librealsense.
    minimum: float
    maximum: float
    step: float
    default: float  # Value used by "Restore default settings".
    value: float

    def accepts(self, value):
        if not self.minimum <= value <= self.maximum:
            return False
        if self.step <= 0:
            return True
        steps = (value - self.minimum) / self.step
        return math.isclose(steps, round(steps), abs_tol=1e-6)


class LiveCamera:
    """The connected camera. Creating it starts the images; ``close`` stops them."""

    def __init__(self):
        self._load_library()
        self._service = None
        self._device = None
        self._open()
        self.name = self._device.name
        self.depth_intrinsics = serialize_intrinsics(self._device.depth_intrinsics)
        self.depth_scale = float(self._device.depth_scale)
        self.color_alignment = self._read_color_alignment()
        self.settings = {}  # SettingState by key.
        self.warnings = []  # (setting key, error) for the depth settings.
        self._initialize_settings()

    def _load_library(self):
        try:
            configure_legacy_realsense()
            include_dir = Path(os.environ["PYRS_INCLUDES"])
            if not (include_dir / "rs.h").is_file():
                raise OSError("Could not find rs.h in {}.".format(include_dir))

            import pyrealsense
            from pyrealsense import constants, core, stream

            if core.lrs is None or core.rsutilwrapper is None:
                raise OSError(
                    "Could not load the bundled camera library. It requires 64-bit "
                    "Python 3.11; start the app with \"Run F200 Studio.bat\"."
                )
        except (ImportError, OSError) as exc:
            raise CameraSupportError(str(exc)) from exc
        self._library = pyrealsense
        self._options = constants.rs_option
        self._stream_ids = constants.rs_stream
        self._streams = stream

    def _open(self):
        size = {"width": WIDTH, "height": HEIGHT, "fps": FPS}
        try:
            self._service = self._library.Service()
            self._device = self._service.Device(
                device_id=0,
                streams=[
                    self._streams.ColorStream(color_format="rgb", **size),
                    self._streams.InfraredStream(**size),
                    self._streams.DepthStream(**size),
                ],
            )
        except self._library.RealsenseError as exc:
            if self._service is not None:
                self._service.stop()
            raise CameraError(str(exc)) from exc

    def _read_color_alignment(self):
        """Return the relation between both cameras, or None if unavailable."""
        try:
            data = serialize_alignment(
                self._device.color_intrinsics,
                self._device.get_device_extrinsics(
                    self._stream_ids.RS_STREAM_DEPTH, self._stream_ids.RS_STREAM_COLOR
                ),
            )
            ColorAlignment(data)
        except (self._library.RealsenseError, ValueError):
            return None  # Distances are still available in the other images.
        return data

    def close(self):
        """Stop the camera. Both parts are released even if one fails."""
        errors = []
        for part in (self._device, self._service):
            if part is None:
                continue
            try:
                part.stop()
            except self._library.RealsenseError as exc:
                errors.append(exc)
        self._device = self._service = None
        if errors:
            raise CameraError(str(errors[0])) from errors[0]

    # ----- Images -----

    def read(self):
        """Wait for the next image set and return it as a ``Frame``."""
        try:
            self._device.wait_for_frames()
            # Copy the images because the library reuses their memory.
            images = {
                "rgb": cv2.cvtColor(self._device.color, cv2.COLOR_RGB2BGR),
                "ir": self._device.infrared.copy(),
                "depth_raw": self._device.depth.copy(),
                "depth_preview": None,
                "xyz": None,
            }
        except self._library.RealsenseError as exc:
            raise CameraError(str(exc)) from exc
        return Frame._from_images(
            images,
            {
                "width": WIDTH,
                "height": HEIGHT,
                "depth_scale_m_per_unit": self.depth_scale,
                "depth_intrinsics": self.depth_intrinsics,
                "color_alignment": self.color_alignment,
            },
        )

    # ----- Settings -----

    def _initialize_settings(self):
        """Read the supported settings and apply the startup values."""
        for setting in CAMERA_SETTINGS:
            option = getattr(self._options, setting.option)
            try:
                limits = self._device.get_device_option_range_ex(option)
                state = SettingState(
                    option, limits.min, limits.max, limits.step, limits.default,
                    self._read_option(option),
                )
            except self._library.RealsenseError as exc:
                # The color settings are optional and are just not shown.
                if setting.group == DEPTH:
                    self.warnings.append((setting.key, str(exc)))
                continue
            if state.maximum <= state.minimum:
                continue
            self.settings[setting.key] = state

            if setting.startup is not None and state.accepts(setting.startup):
                state.default = setting.startup
                if not math.isclose(state.value, setting.startup):
                    try:
                        self._write_option(state, setting.startup)
                    except CameraError as exc:
                        self.warnings.append((setting.key, str(exc)))

    def _read_option(self, option):
        return float(self._device.get_device_option(option))

    def _write_option(self, state, value):
        try:
            self._device.set_device_option(state.option, value)
        except self._library.RealsenseError as exc:
            raise CameraError(str(exc)) from exc
        finally:
            state.value = self._read_option(state.option)

    def change_setting(self, key, value):
        """Change a setting. The related ones are read again from the camera."""
        try:
            self._write_option(self.settings[key], value)
        finally:
            # An automatic setting and the value it controls change each other.
            for setting in CAMERA_SETTINGS:
                if setting.key in self.settings and (
                    setting.automatic == key
                    or setting.key == SETTINGS_BY_KEY[key].automatic
                ):
                    state = self.settings[setting.key]
                    state.value = self._read_option(state.option)

    def restore_settings(self):
        """Restore the default values and return the keys that failed."""
        failed = []
        # Automatic settings go last because changing a value turns them off.
        for key in sorted(self.settings, key=lambda key: SETTINGS_BY_KEY[key].switch):
            automatic = self.settings.get(SETTINGS_BY_KEY[key].automatic)
            if automatic is not None and automatic.default:
                continue  # The camera will choose this value itself.
            try:
                self._write_option(self.settings[key], self.settings[key].default)
            except CameraError:
                failed.append(key)
        for state in self.settings.values():
            state.value = self._read_option(state.option)
        return failed

    def setting_values(self):
        """Return the current values by key, as saved in recordings and shots."""
        return {key: state.value for key, state in self.settings.items()}
