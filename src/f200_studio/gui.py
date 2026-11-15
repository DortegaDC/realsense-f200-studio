"""Desktop application for viewing and recording an Intel RealSense F200.

The camera remains off when the application opens. Select View or REC to start
it. Recordings include the calibration needed to reconstruct XYZ during playback.
"""

import json
import math
import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
from PIL import Image, ImageTk

from .camera import colorize_depth, configure_legacy_realsense
from .xyz import serialize_intrinsics, validate_intrinsics, xyz_lab_image
from .recording import RecordingWriter


SETTING_SPECS = (
    ("Accuracy", "RS_OPTION_F200_ACCURACY", 2),
    ("FilterOption", "RS_OPTION_F200_FILTER_OPTION", 5),
    ("LaserPower", "RS_OPTION_F200_LASER_POWER", 16),
    ("MotionRangeTradeOff", "RS_OPTION_F200_MOTION_RANGE", 0),
    ("DepthConfidenceThreshold", "RS_OPTION_F200_CONFIDENCE_THRESHOLD", 6),
)

BACKGROUND = "#101318"
PANEL = "#191e26"
PANEL_HIGHLIGHT = "#242b35"
TEXT = "#e6edf3"
MUTED_TEXT = "#98a5b3"
ACCENT = "#19b8a6"
ACCENT_HOVER = "#25c7b5"
DANGER = "#a8384b"
DANGER_HOVER = "#c34a5d"


class F200App:
    """Manage camera, playback, and Tk controls."""

    def __init__(self, root):
        self.root = root
        self.root.title("F200 Studio")
        self.root.geometry("1180x820")
        self.root.minsize(800, 620)
        self._configure_theme()

        self.mode = "idle"
        self.service = None
        self.camera = None
        self.pyrs = None
        self.recording = None
        self.player = None
        self.playback_frames = 0
        self.playback_fps = 30
        self.playback_index = 0
        self.playback_paused = True
        self.playback_after_id = None
        self.live_after_id = None
        self.pending_option_updates = {}
        self.option_controls = {}
        self.option_values = {}
        self.recorded_camera_options = {}
        self.current_frames = None
        self.current_image = None
        self.photo = None
        self.image_type = tk.StringVar(value="RGB")
        self.status = tk.StringVar(
            value="Ready. A camera is only needed for View and REC."
        )
        self.frame_status = tk.StringVar(value="")
        self._building_settings = False

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._update_controls()

    def _configure_theme(self):
        self.root.configure(background=BACKGROUND)
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            ".",
            background=BACKGROUND,
            foreground=TEXT,
            font=("Segoe UI", 9),
        )
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
        style.configure("Title.TLabel", background=PANEL, foreground=TEXT,
                        font=("Segoe UI Semibold", 18))
        style.configure("Subtitle.TLabel", background=PANEL, foreground=MUTED_TEXT,
                        font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED_TEXT)
        style.configure("Status.TLabel", background=PANEL, foreground=MUTED_TEXT,
                        padding=(16, 9))
        style.configure(
            "TButton", background=PANEL_HIGHLIGHT, foreground=TEXT,
            borderwidth=0, padding=(13, 8), font=("Segoe UI Semibold", 9),
        )
        style.map(
            "TButton",
            background=[
                ("disabled", PANEL),
                ("pressed", ACCENT),
                ("active", "#303946"),
            ],
            foreground=[("disabled", "#687381"), ("pressed", BACKGROUND)],
        )
        style.configure("Accent.TButton", background="#147f77", foreground="#ffffff")
        style.map(
            "Accent.TButton",
            background=[("disabled", PANEL), ("pressed", ACCENT), ("active", ACCENT_HOVER)],
        )
        style.configure("Danger.TButton", background=DANGER, foreground="#ffffff")
        style.map(
            "Danger.TButton",
            background=[("disabled", PANEL), ("pressed", DANGER), ("active", DANGER_HOVER)],
        )
        style.configure(
            "TCombobox",
            fieldbackground=PANEL_HIGHLIGHT,
            background=PANEL_HIGHLIGHT,
            foreground=TEXT,
            arrowcolor=TEXT,
            padding=6,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL_HIGHLIGHT)],
            foreground=[("readonly", TEXT)],
        )
        style.configure(
            "TLabelframe",
            background=PANEL,
            bordercolor="#303946",
            relief=tk.SOLID,
        )
        style.configure(
            "TLabelframe.Label",
            background=PANEL,
            foreground=MUTED_TEXT,
            font=("Segoe UI Semibold", 9),
        )

    def _build_ui(self):
        header = ttk.Frame(self.root, style="Panel.TFrame", padding=(18, 14))
        header.pack(fill=tk.X)
        brand = ttk.Frame(header, style="Panel.TFrame")
        brand.pack(side=tk.LEFT)
        ttk.Label(brand, text="F200 STUDIO", style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(
            brand,
            text="RGB  /  INFRARED  /  DEPTH  /  XYZ",
            style="Subtitle.TLabel",
        ).pack(anchor=tk.W, pady=(2, 0))

        toolbar = ttk.Frame(header, style="Panel.TFrame")
        toolbar.pack(side=tk.RIGHT, anchor=tk.CENTER)
        self.view_button = ttk.Button(
            toolbar, text="View", style="Accent.TButton", command=self.start_view
        )
        self.view_button.pack(side=tk.LEFT, padx=3)
        self.stop_button = ttk.Button(toolbar, text="Stop", command=self.stop)
        self.stop_button.pack(side=tk.LEFT, padx=3)
        self.load_button = ttk.Button(toolbar, text="Load", command=self.load_recording)
        self.load_button.pack(side=tk.LEFT, padx=3)
        self.record_button = ttk.Button(
            toolbar, text="REC", style="Accent.TButton", command=self.toggle_recording
        )
        self.record_button.pack(side=tk.LEFT, padx=3)
        self.shot_button = ttk.Button(toolbar, text="Shot", command=self.save_shot)
        self.shot_button.pack(side=tk.LEFT, padx=3)

        image_controls = ttk.Frame(self.root, style="Panel.TFrame", padding=(16, 9))
        image_controls.pack(fill=tk.X, pady=(1, 0))
        ttk.Label(
            image_controls, text="Image stream", style="Muted.TLabel"
        ).pack(side=tk.LEFT, padx=(0, 9))
        self.type_box = ttk.Combobox(
            image_controls,
            textvariable=self.image_type,
            values=("RGB", "IR", "Depth", "XYZ"),
            state="readonly",
            width=12,
        )
        self.type_box.pack(side=tk.LEFT)
        self.type_box.bind("<<ComboboxSelected>>", self._on_image_type_changed)

        self.image_label = ttk.Label(
            self.root,
            anchor=tk.CENTER,
            text="Camera is off - select View or REC, or Load a recording.",
            background="#080a0e",
            foreground=MUTED_TEXT,
        )
        self.image_label.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
        self.image_label.bind("<Configure>", self._render_current_image)

        player_bar = ttk.Frame(self.root, style="Panel.TFrame", padding=(16, 9))
        player_bar.pack(fill=tk.X)
        self.previous_button = ttk.Button(
            player_bar, text="Previous frame", command=lambda: self._step_playback(-1)
        )
        self.previous_button.pack(side=tk.LEFT, padx=(0, 6))
        self.play_button = ttk.Button(
            player_bar, text="Play", command=self._toggle_playback
        )
        self.play_button.pack(side=tk.LEFT, padx=3)
        self.next_button = ttk.Button(
            player_bar, text="Next frame", command=lambda: self._step_playback(1)
        )
        self.next_button.pack(side=tk.LEFT, padx=(6, 3))
        ttk.Label(
            player_bar, textvariable=self.frame_status, style="Muted.TLabel"
        ).pack(side=tk.RIGHT, padx=5)

        settings = ttk.LabelFrame(
            self.root,
            text="Camera settings - available in live view",
            padding=(12, 8),
        )
        settings.pack(fill=tk.X, padx=12, pady=(8, 8))
        self.settings_frame = settings
        ttk.Label(
            settings,
            text="Ranges are read from the camera. Requested startup values: "
            "Accuracy 2, FilterOption 5, LaserPower 16, MotionRangeTradeOff 0, "
            "DepthConfidenceThreshold 6.",
            wraplength=1100,
            style="Muted.TLabel",
        ).pack(anchor=tk.W, padx=4, pady=(0, 5))
        self.settings_rows = ttk.Frame(settings, style="Panel.TFrame")
        self.settings_rows.pack(fill=tk.X)

        ttk.Label(
            self.root, textvariable=self.status, style="Status.TLabel", anchor=tk.W
        ).pack(fill=tk.X)

    def _update_controls(self):
        live = self.mode == "live"
        playback = self.mode == "playback"
        has_image = self.current_frames is not None

        self.view_button.configure(state=tk.DISABLED if live else tk.NORMAL)
        self.stop_button.configure(state=tk.NORMAL if self.mode != "idle" else tk.DISABLED)
        self.load_button.configure(state=tk.NORMAL)
        self.record_button.configure(
            state=tk.NORMAL if self.mode in ("idle", "live") else tk.DISABLED,
            text="Stop REC" if self.recording is not None else "REC",
            style="Danger.TButton" if self.recording is not None else "Accent.TButton",
        )
        self.shot_button.configure(state=tk.NORMAL if has_image else tk.DISABLED)
        player_state = tk.NORMAL if playback else tk.DISABLED
        self.previous_button.configure(state=player_state)
        self.play_button.configure(state=player_state)
        self.next_button.configure(state=player_state)
        for control in self.option_controls.values():
            control.configure(state=tk.NORMAL if live else tk.DISABLED)
        self.play_button.configure(
            text="Pause" if playback and not self.playback_paused else "Play"
        )

    def _open_camera(self):
        """Initialize the SDK only when the user selects View or REC."""
        default_include_dir = (
            Path(__file__).resolve().parents[2]
            / "native"
            / "librealsense"
            / "include"
            / "librealsense"
        )
        include_dir = Path(
            os.environ.get("PYRS_INCLUDES", str(default_include_dir))
        )
        if not (include_dir / "rs.h").is_file():
            raise OSError(
                "Missing librealsense header: {}. Set PYRS_INCLUDES to the "
                "directory containing rs.h. The camera driver/runtime alone "
                "does not provide this development header.".format(
                    include_dir / "rs.h"
                )
            )

        configure_legacy_realsense()
        include_dir = Path(os.environ["PYRS_INCLUDES"])
        if not (include_dir / "rs.h").is_file():
            raise OSError("Could not find rs.h in {}.".format(include_dir))

        import pyrealsense as pyrs
        from pyrealsense import core as pyrs_core
        from pyrealsense.constants import rs_option
        from pyrealsense.stream import ColorStream, DepthStream, InfraredStream

        if pyrs_core.lrs is None or pyrs_core.rsutilwrapper is None:
            raise OSError(
                "Could not load librealsense.dll or the rsutilwrapper extension."
            )

        self.pyrs = pyrs
        self.rs_option = rs_option
        service = None
        try:
            service = pyrs.Service()
            camera = service.Device(
                device_id=0,
                streams=[
                    ColorStream(width=640, height=480, fps=30, color_format="rgb"),
                    InfraredStream(width=640, height=480, fps=30),
                    DepthStream(width=640, height=480, fps=30),
                ],
            )
        except pyrs.RealsenseError:
            if service is not None:
                service.stop()
            raise

        self.service = service
        self.camera = camera
        self.depth_intrinsics = serialize_intrinsics(camera.depth_intrinsics)
        self.depth_scale = float(camera.depth_scale)
        warnings = self._initialize_camera_settings()
        self._build_setting_sliders()
        return warnings

    @staticmethod
    def _is_supported_value(option_range, value):
        if value < option_range.min or value > option_range.max:
            return False
        if option_range.step > 0:
            steps = (value - option_range.min) / option_range.step
            return math.isclose(steps, round(steps), abs_tol=1e-6)
        return True

    def _initialize_camera_settings(self):
        """Read device ranges and apply each requested startup value if supported."""
        warnings = []
        self.option_values = {}
        for label, option_name, requested in SETTING_SPECS:
            option = getattr(self.rs_option, option_name)
            try:
                option_range = self.camera.get_device_option_range_ex(option)
                current = float(self.camera.get_device_option(option))
            except self.pyrs.RealsenseError as exc:
                warnings.append("{} is unavailable: {}".format(label, exc))
                continue

            if self._is_supported_value(option_range, requested):
                if not math.isclose(current, requested):
                    try:
                        self.camera.set_device_option(option, requested)
                        current = float(self.camera.get_device_option(option))
                    except self.pyrs.RealsenseError as exc:
                        warnings.append(
                            "{} kept its current value {}: {}".format(
                                label, current, exc
                            )
                        )
            else:
                warnings.append(
                    "{}: startup value {} is outside the range {}-{}; "
                    "keeping {}.".format(
                        label, requested, option_range.min, option_range.max, current
                    )
                )
            self.option_values[label] = {
                "option": option,
                "range": option_range,
                "value": current,
            }
        return warnings

    def _build_setting_sliders(self):
        for child in self.settings_rows.winfo_children():
            child.destroy()
        self.option_controls.clear()
        self.pending_option_updates.clear()
        self._building_settings = True

        for column, (label, _, _) in enumerate(SETTING_SPECS):
            setting = self.option_values.get(label)
            if setting is None:
                continue
            option_range = setting["range"]
            ttk.Label(
                self.settings_rows, text=label, style="Panel.TLabel"
            ).grid(
                row=0, column=column, padx=6, sticky=tk.W
            )
            resolution = option_range.step if option_range.step > 0 else 1
            control = tk.Scale(
                self.settings_rows,
                from_=option_range.min,
                to=option_range.max,
                resolution=resolution,
                orient=tk.HORIZONTAL,
                length=175,
                showvalue=True,
                background=PANEL,
                foreground=TEXT,
                troughcolor=PANEL_HIGHLIGHT,
                activebackground=ACCENT,
                highlightbackground=PANEL,
                highlightcolor=ACCENT,
                highlightthickness=0,
                borderwidth=0,
                sliderrelief=tk.FLAT,
                command=lambda value, name=label: self._on_setting_change(name, value),
            )
            control.set(setting["value"])
            control.grid(row=1, column=column, padx=4, sticky=tk.EW)
            self.settings_rows.columnconfigure(column, weight=1)
            self.option_controls[label] = control
        self._building_settings = False
        self._update_controls()

    def _on_setting_change(self, label, value):
        if self._building_settings or self.mode != "live":
            return
        if label in self.pending_option_updates:
            self.root.after_cancel(self.pending_option_updates.pop(label))
        self.pending_option_updates[label] = self.root.after(
            180, lambda: self._apply_setting(label, float(value))
        )

    def _apply_setting(self, label, value):
        self.pending_option_updates.pop(label, None)
        setting = self.option_values.get(label)
        if setting is None or self.camera is None:
            return
        try:
            self.camera.set_device_option(setting["option"], value)
            setting["value"] = float(self.camera.get_device_option(setting["option"]))
            if self.recording is not None:
                self.recording.camera_options[label] = setting["value"]
            self.status.set("{} set to {}.".format(label, setting["value"]))
        except self.pyrs.RealsenseError as exc:
            self.status.set("Could not set {}: {}".format(label, exc))
            self.option_controls[label].set(setting["value"])

    def start_view(self):
        if self.mode == "live":
            return
        if self.mode != "idle":
            self.stop()
        try:
            warnings = self._open_camera()
        except (ImportError, OSError) as exc:
            messagebox.showerror(
                "Camera support unavailable",
                "{}\n\nYou can still use Load to play existing recordings.".format(
                    exc
                ),
                parent=self.root,
            )
            return
        except self.pyrs.RealsenseError as exc:
            messagebox.showerror("Could not start the F200", str(exc), parent=self.root)
            return

        self.mode = "live"
        self.status.set("Camera connected: {}.".format(self.camera.name))
        if warnings:
            messagebox.showwarning(
                "F200 settings",
                "\n".join(warnings),
                parent=self.root,
            )
        self._update_controls()
        self._schedule_live_frame(1)

    def _schedule_live_frame(self, delay_ms=1):
        if self.mode == "live":
            self.live_after_id = self.root.after(delay_ms, self._live_frame)

    def _live_frame(self):
        self.live_after_id = None
        if self.mode != "live" or self.camera is None:
            return
        try:
            self.camera.wait_for_frames()
            rgb = cv2.cvtColor(self.camera.color, cv2.COLOR_RGB2BGR)
            infrared = self.camera.infrared.copy()
            depth = self.camera.depth.copy()
            frames = {
                "RGB": rgb,
                "IR": infrared,
                "DepthRaw": depth,
                "Depth": colorize_depth(depth, self.depth_scale),
            }
            first_image = self.current_frames is None
            self.current_frames = frames
            if first_image:
                self._update_controls()
            if self.recording is not None:
                self.recording.write(rgb, infrared, depth)
            self._show_selected_image()
            self._schedule_live_frame(1)
        except (OSError, cv2.error, ValueError) as exc:
            self._stop_all(complete=False)
            messagebox.showerror("Frame capture error", str(exc), parent=self.root)
        except self.pyrs.RealsenseError as exc:
            self._stop_all(complete=False)
            messagebox.showerror("F200 error", str(exc), parent=self.root)

    def toggle_recording(self):
        if self.recording is not None:
            try:
                self.recording.close()
            except OSError as exc:
                messagebox.showerror("Could not finish recording", str(exc), parent=self.root)
                return
            self.status.set(
                "Recording saved to {}.".format(self.recording.output_dir)
            )
            self.recording = None
            self._update_controls()
            return

        parent_dir = filedialog.askdirectory(
            parent=self.root,
            title="Choose where to save the recording",
            mustexist=True,
        )
        if not parent_dir:
            return
        folder_name = simpledialog.askstring(
            "New recording folder",
            "Folder name (a new folder will be created here):",
            initialvalue="F200_{}".format(datetime.now().strftime("%Y%m%d_%H%M%S")),
            parent=self.root,
        )
        if folder_name is None:
            return

        if self.mode == "idle":
            self.start_view()
            if self.mode != "live":
                return
        try:
            self.recording = RecordingWriter(
                parent_dir,
                (self.camera.depth_intrinsics.height, self.camera.depth_intrinsics.width),
                fps=30,
                depth_scale=self.depth_scale,
                depth_intrinsics=self.depth_intrinsics,
                camera_options={
                    label: setting["value"]
                    for label, setting in self.option_values.items()
                },
                folder_name=folder_name,
            )
        except (KeyError, OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Could not start recording", str(exc), parent=self.root)
            return
        self.status.set("Recording to {}.".format(self.recording.output_dir))
        self._update_controls()

    def _stop_all(self, complete=True):
        if self.live_after_id is not None:
            self.root.after_cancel(self.live_after_id)
            self.live_after_id = None
        if self.playback_after_id is not None:
            self.root.after_cancel(self.playback_after_id)
            self.playback_after_id = None

        if self.recording is not None:
            try:
                self.recording.close(complete=complete)
            except OSError as exc:
                messagebox.showerror(
                    "Could not finish recording", str(exc), parent=self.root
                )
            self.recording = None
        self._close_player()

        camera_error = None
        if self.camera is not None:
            try:
                self.camera.stop()
            except self.pyrs.RealsenseError as exc:
                camera_error = exc
            self.camera = None
        if self.service is not None:
            try:
                self.service.stop()
            except self.pyrs.RealsenseError as exc:
                camera_error = camera_error or exc
            self.service = None

        for callback_id in self.pending_option_updates.values():
            self.root.after_cancel(callback_id)
        self.pending_option_updates.clear()
        self.current_frames = None
        self.current_image = None
        self.mode = "idle"
        self.frame_status.set("")
        self.status.set("Camera is off.")
        self.image_label.configure(
            image="", text="Camera is off - select View or REC, or Load a recording."
        )
        self.photo = None
        self._update_controls()
        if camera_error is not None:
            messagebox.showerror("Could not stop the F200", str(camera_error), parent=self.root)

    def stop(self):
        if self.mode == "idle":
            return
        self._stop_all(complete=True)

    def _close_player(self):
        if self.player is not None:
            for capture in self.player.values():
                capture.release()
            self.player = None

    def load_recording(self):
        recording_dir = filedialog.askdirectory(
            parent=self.root,
            title="Select a recording folder",
            mustexist=True,
        )
        if not recording_dir:
            return

        try:
            player, metadata = self._open_recording(Path(recording_dir))
        except (KeyError, OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Could not load recording", str(exc), parent=self.root)
            return

        self._stop_all(complete=True)
        self.player = player
        self.playback_frames = metadata["frames"]
        self.playback_fps = float(metadata["fps"])
        self.playback_index = 0
        self.playback_paused = False
        self.depth_scale = float(metadata["depth_scale_m_per_unit"])
        self.depth_intrinsics = metadata["depth_intrinsics"]
        self.recorded_camera_options = metadata.get("camera_options", {})
        self.recording_dir = Path(recording_dir)
        self.recording_files = metadata["files"]
        self.mode = "playback"
        self.status.set("Playing {}.".format(self.recording_dir))
        self._update_controls()
        self._playback_frame()

    @staticmethod
    def _open_recording(recording_dir):
        metadata_path = recording_dir / "recording.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict) or not metadata.get("complete"):
            raise ValueError("This folder does not contain a completed recording.")
        if metadata.get("format_version") != 1:
            raise ValueError("This recording format is not supported.")
        intrinsics = metadata.get("depth_intrinsics")
        if not isinstance(intrinsics, dict):
            raise ValueError(
                "The recording does not include XYZ calibration. "
                "Load a recording created by this application."
            )
        frames = metadata.get("frames")
        fps = metadata.get("fps")
        depth_scale = metadata.get("depth_scale_m_per_unit")
        files = metadata.get("files")
        if not isinstance(frames, int) or frames <= 0:
            raise ValueError("The recording contains no frames.")
        if not isinstance(fps, (int, float)) or fps <= 0:
            raise ValueError("The frame rate is invalid.")
        if not isinstance(depth_scale, (int, float)) or depth_scale <= 0:
            raise ValueError("The depth scale is invalid.")
        if not isinstance(files, dict):
            raise ValueError("The recording file list is missing.")
        if not all(
            isinstance(files.get(key), str)
            for key in ("rgb", "infrared", "depth_preview", "depth_raw", "timestamps")
        ):
            raise ValueError("The recording file names are invalid.")
        intrinsics = validate_intrinsics(intrinsics)
        if (intrinsics["width"], intrinsics["height"]) != (
            metadata.get("width"),
            metadata.get("height"),
        ):
            raise ValueError("The calibration does not match the video resolution.")
        metadata["depth_intrinsics"] = intrinsics

        player = {}
        recording_root = recording_dir.resolve()

        def local_path(relative_path):
            path = (recording_root / relative_path).resolve()
            if recording_root not in path.parents:
                raise ValueError("The recording contains an invalid file path.")
            return path

        try:
            for key, file_key in (
                ("RGB", "rgb"),
                ("IR", "infrared"),
                ("Depth", "depth_preview"),
            ):
                path = local_path(files[file_key])
                capture = cv2.VideoCapture(str(path))
                if not capture.isOpened():
                    capture.release()
                    raise OSError("Could not open video {}.".format(path))
                player[key] = capture

            depth_dir = local_path(files["depth_raw"])
            if not depth_dir.is_dir():
                raise OSError("The raw depth folder is missing.")
            if not local_path(files["timestamps"]).is_file():
                raise OSError("The recording is missing timestamps.csv.")
        except (KeyError, OSError, ValueError, cv2.error):
            for capture in player.values():
                capture.release()
            raise
        return player, metadata

    def _read_video_frame(self, key, frame_index):
        capture = self.player[key]
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        success, frame = capture.read()
        if not success or frame is None:
            raise OSError(
                "Could not read frame {} from the {} video.".format(frame_index, key)
            )
        return frame

    def _playback_frame(self):
        self.playback_after_id = None
        if self.mode != "playback" or self.player is None:
            return
        try:
            rgb = self._read_video_frame("RGB", self.playback_index)
            infrared_bgr = self._read_video_frame("IR", self.playback_index)
            depth_preview = self._read_video_frame("Depth", self.playback_index)
            depth_path = (
                self.recording_dir
                / self.recording_files["depth_raw"]
                / "frame_{:08d}.png".format(self.playback_index)
            )
            depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
            if depth is None:
                raise OSError("Could not read raw depth: {}".format(depth_path))
            if depth.dtype != "uint16" or depth.ndim != 2:
                raise ValueError("Raw depth must be a single-channel uint16 image.")

            first_image = self.current_frames is None
            self.current_frames = {
                "RGB": rgb,
                "IR": cv2.cvtColor(infrared_bgr, cv2.COLOR_BGR2GRAY),
                "DepthRaw": depth,
                "Depth": depth_preview,
                "XYZ": xyz_lab_image(
                    depth, self.depth_scale, self.depth_intrinsics
                ),
            }
            if first_image:
                self._update_controls()
            self.frame_status.set(
                "Frame {} / {}".format(self.playback_index + 1, self.playback_frames)
            )
            self._show_selected_image()
        except (OSError, ValueError, cv2.error) as exc:
            self.playback_paused = True
            self._update_controls()
            messagebox.showerror("Playback error", str(exc), parent=self.root)
            return

        if not self.playback_paused and self.playback_index < self.playback_frames - 1:
            delay = max(1, round(1000 / self.playback_fps))
            self.playback_after_id = self.root.after(delay, self._advance_playback)
        elif self.playback_index >= self.playback_frames - 1:
            self.playback_paused = True
            self._update_controls()

    def _advance_playback(self):
        self.playback_after_id = None
        if self.mode == "playback" and not self.playback_paused:
            self.playback_index += 1
            self._playback_frame()

    def _toggle_playback(self):
        if self.mode != "playback":
            return
        if self.playback_paused:
            if self.playback_index >= self.playback_frames - 1:
                self.playback_index = 0
            self.playback_paused = False
            self._playback_frame()
        else:
            self.playback_paused = True
            if self.playback_after_id is not None:
                self.root.after_cancel(self.playback_after_id)
                self.playback_after_id = None
            self._update_controls()

    def _step_playback(self, direction):
        if self.mode != "playback":
            return
        if self.playback_after_id is not None:
            self.root.after_cancel(self.playback_after_id)
            self.playback_after_id = None
        self.playback_paused = True
        self.playback_index = min(
            self.playback_frames - 1,
            max(0, self.playback_index + direction),
        )
        self._playback_frame()

    def _on_image_type_changed(self, event):
        if event.widget is self.type_box:
            self._show_selected_image()

    def _show_selected_image(self):
        if self.current_frames is None:
            return
        key = self.image_type.get()
        if key == "XYZ" and key not in self.current_frames:
            self.current_frames[key] = xyz_lab_image(
                self.current_frames["DepthRaw"],
                self.depth_scale,
                self.depth_intrinsics,
            )
        self.current_image = self.current_frames[key]
        self._render_current_image()

    def _render_current_image(self, event=None):
        if event is not None and event.widget is not self.image_label:
            return
        if self.current_image is None:
            return
        height, width = self.current_image.shape[:2]
        available_width = max(1, self.image_label.winfo_width() - 12)
        available_height = max(1, self.image_label.winfo_height() - 12)
        scale = min(available_width / width, available_height / height)
        display_size = (max(1, int(width * scale)), max(1, int(height * scale)))

        if self.current_image.ndim == 2:
            pil_image = Image.fromarray(self.current_image)
        else:
            rgb = cv2.cvtColor(self.current_image, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb)
        if display_size != (width, height):
            pil_image = pil_image.resize(display_size, Image.Resampling.BILINEAR)
        self.photo = ImageTk.PhotoImage(pil_image)
        self.image_label.configure(image=self.photo, text="")

    def save_shot(self):
        if self.current_frames is None or self.current_image is None:
            return
        parent_dir = filedialog.askdirectory(
            parent=self.root,
            title="Choose where to save the Shot folder",
            mustexist=True,
        )
        if not parent_dir:
            return
        folder_name = simpledialog.askstring(
            "New Shot folder",
            "Folder name (a new folder will be created here):",
            initialvalue="Shot_{}".format(datetime.now().strftime("%Y%m%d_%H%M%S")),
            parent=self.root,
        )
        if folder_name is None:
            return

        try:
            frames = self.current_frames
            rgb = frames.get("RGB")
            infrared = frames.get("IR")
            depth = frames.get("DepthRaw")
            if rgb is None or infrared is None or depth is None:
                raise ValueError("The displayed frame is missing a required stream.")
            if depth.dtype.name != "uint16" or depth.ndim != 2:
                raise ValueError("Raw depth must be a single-channel uint16 image.")

            xyz = frames.get("XYZ")
            if xyz is None:
                xyz = xyz_lab_image(depth, self.depth_scale, self.depth_intrinsics)
                frames["XYZ"] = xyz

            destination = RecordingWriter._create_output_dir(
                Path(parent_dir), folder_name
            )
            images = (
                ("rgb.png", rgb),
                ("ir.png", infrared),
                ("xyz.png", xyz),
                ("depth.png", depth),
            )
            for filename, image in images:
                path = destination / filename
                if not cv2.imwrite(str(path), image):
                    raise OSError("OpenCV could not save {}".format(path))

            height, width = depth.shape
            metadata = {
                "format_version": 1,
                "kind": "shot",
                "created_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "width": width,
                "height": height,
                "depth_scale_m_per_unit": self.depth_scale,
                "depth_intrinsics": self.depth_intrinsics,
                "camera_options": self.option_values_as_json(),
                "frame_index": (
                    self.playback_index if self.mode == "playback" else None
                ),
                "files": {
                    "rgb": "rgb.png",
                    "ir": "ir.png",
                    "xyz": "xyz.png",
                    "depth": "depth.png",
                },
            }
            (destination / "metadata.json").write_text(
                json.dumps(metadata, indent=2, ensure_ascii=True) + "\n",
                encoding="utf-8",
            )
        except (OSError, cv2.error) as exc:
            messagebox.showerror("Could not save image", str(exc), parent=self.root)
            return
        except ValueError as exc:
            messagebox.showerror("Could not save Shot", str(exc), parent=self.root)
            return
        self.status.set("Shot saved to {}.".format(destination))

    def option_values_as_json(self):
        if self.mode == "playback":
            return self.recorded_camera_options
        return {
            label: setting["value"]
            for label, setting in self.option_values.items()
        }

    def _on_close(self):
        if self.mode != "idle":
            self._stop_all(complete=True)
        self.root.destroy()


def main():
    root = tk.Tk()
    F200App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
