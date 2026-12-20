"""Desktop application for viewing and recording an Intel RealSense F200.

The camera remains off when the application opens. Select View or REC to start
it. Each recording (.f200video) or shot (.f200shot) is saved as a single file.
"""

import math
import os
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
from PIL import Image, ImageTk

from .api import Frame, Sequence
from .camera import colorize_depth, configure_legacy_realsense
from .driver import is_driver_installed, launch_installer, prepare_installer
from .convert import export_video, import_folders
from .recording import RecordingWriter
from .storage import SHOT_EXTENSION, VIDEO_EXTENSION, save_shot
from .xyz import serialize_intrinsics, xyz_lab_image


SETTING_SPECS = (
    ("Accuracy", "RS_OPTION_F200_ACCURACY", 2),
    ("FilterOption", "RS_OPTION_F200_FILTER_OPTION", 5),
    ("LaserPower", "RS_OPTION_F200_LASER_POWER", 16),
    ("MotionRangeTradeOff", "RS_OPTION_F200_MOTION_RANGE", 0),
    ("DepthConfidenceThreshold", "RS_OPTION_F200_CONFIDENCE_THRESHOLD", 6),
)

# Recordings stay with the app, so its folder can be moved as a whole.
RECORDINGS_DIR = Path(__file__).resolve().parents[2] / "recordings"
VIDEO_TYPES = (("F200 recording", "*" + VIDEO_EXTENSION),)
SHOT_TYPES = (("F200 shot", "*" + SHOT_EXTENSION),)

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
        self.playback_times_ms = []
        self.playback_clock_start = None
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
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.pan_anchor = None
        self.image_type = tk.StringVar(value="RGB")
        self.zoom_status = tk.StringVar(value="Fit - 100%")
        self.status = tk.StringVar(
            value="Ready. A camera is only needed for View and REC."
        )
        self.frame_status = tk.StringVar(value="")
        self._building_settings = False
        self.exporting = False
        self.importing = False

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

        content = ttk.Frame(self.root, style="TFrame")
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.sidebar_container = ttk.Frame(
            content, style="Panel.TFrame", width=300
        )
        self.sidebar_container.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar_container.pack_propagate(False)
        self.sidebar_canvas = tk.Canvas(
            self.sidebar_container,
            background=PANEL,
            highlightthickness=0,
            borderwidth=0,
            width=284,
        )
        self.sidebar_scrollbar = ttk.Scrollbar(
            self.sidebar_container,
            orient=tk.VERTICAL,
            command=self.sidebar_canvas.yview,
        )
        self.sidebar_canvas.configure(yscrollcommand=self.sidebar_scrollbar.set)
        self.sidebar_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.sidebar_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        sidebar = ttk.Frame(self.sidebar_canvas, style="Panel.TFrame", padding=12)
        self.sidebar = sidebar
        self.sidebar_window = self.sidebar_canvas.create_window(
            (0, 0), window=sidebar, anchor=tk.NW
        )
        sidebar.bind("<Configure>", self._update_sidebar_scrollregion)
        self.sidebar_canvas.bind("<Configure>", self._resize_sidebar_content)
        self.root.bind_all("<MouseWheel>", self._on_sidebar_mouse_wheel, add="+")

        image_panel = ttk.Frame(content, style="Panel.TFrame")
        image_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        self.image_canvas = tk.Canvas(
            image_panel,
            background="#080a0e",
            highlightthickness=0,
            borderwidth=0,
        )
        self.image_canvas.pack(fill=tk.BOTH, expand=True)
        self._canvas_image = self.image_canvas.create_image(0, 0, anchor=tk.CENTER)
        self._canvas_message = self.image_canvas.create_text(
            0,
            0,
            text="Camera is off - select View or REC, or Load Video/Shot.",
            fill=MUTED_TEXT,
            font=("Segoe UI", 11),
            justify=tk.CENTER,
            width=500,
        )
        self.image_canvas.bind("<Configure>", self._render_current_image)
        self.image_canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.image_canvas.bind("<ButtonPress-3>", self._start_pan)
        self.image_canvas.bind("<B3-Motion>", self._drag_pan)
        self.image_canvas.bind("<ButtonRelease-3>", self._end_pan)

        toolbar = ttk.Frame(sidebar, style="Panel.TFrame")
        toolbar.pack(fill=tk.X)
        self.view_button = ttk.Button(
            toolbar, text="View", style="Accent.TButton", command=self.start_view
        )
        self.view_button.grid(row=0, column=0, padx=3, pady=3, sticky=tk.EW)
        self.stop_button = ttk.Button(toolbar, text="Stop", command=self.stop)
        self.stop_button.grid(row=0, column=1, padx=3, pady=3, sticky=tk.EW)
        self.load_button = ttk.Button(
            toolbar, text="Load Video", command=self.load_recording
        )
        self.load_button.grid(row=1, column=0, padx=3, pady=3, sticky=tk.EW)
        self.record_button = ttk.Button(
            toolbar, text="REC", style="Accent.TButton", command=self.toggle_recording
        )
        self.record_button.grid(row=1, column=1, padx=3, pady=3, sticky=tk.EW)
        self.load_shot_button = ttk.Button(
            toolbar, text="Load Shot", command=self.load_shot
        )
        self.load_shot_button.grid(row=2, column=0, padx=3, pady=3, sticky=tk.EW)
        self.shot_button = ttk.Button(toolbar, text="Shot", command=self.save_shot)
        self.shot_button.grid(row=2, column=1, padx=3, pady=3, sticky=tk.EW)
        toolbar.columnconfigure(0, weight=1)
        toolbar.columnconfigure(1, weight=1)

        image_controls = ttk.LabelFrame(
            sidebar, text="Image stream", padding=(9, 7)
        )
        image_controls.pack(fill=tk.X, pady=(10, 0))
        self.type_box = ttk.Combobox(
            image_controls,
            textvariable=self.image_type,
            values=("RGB", "IR", "Depth", "XYZ"),
            state="readonly",
            width=16,
        )
        self.type_box.grid(row=0, column=0, sticky=tk.EW)
        self.type_box.bind("<<ComboboxSelected>>", self._on_image_type_changed)
        self.fit_button = ttk.Button(
            image_controls, text="Fit", command=self._reset_image_view
        )
        self.fit_button.grid(row=0, column=1, padx=(6, 0), sticky=tk.EW)
        image_controls.columnconfigure(0, weight=1)
        ttk.Label(
            image_controls,
            text="Wheel to zoom; right-drag to pan.",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(5, 0))
        ttk.Label(
            image_controls, textvariable=self.zoom_status, style="Muted.TLabel"
        ).grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=(3, 0))

        player_bar = ttk.LabelFrame(sidebar, text="Playback", padding=(8, 7))
        player_bar.pack(fill=tk.X, pady=(10, 0))
        self.previous_button = ttk.Button(
            player_bar, text="Prev", command=lambda: self._step_playback(-1)
        )
        self.previous_button.grid(row=0, column=0, padx=(0, 3), sticky=tk.EW)
        self.play_button = ttk.Button(
            player_bar, text="Play", command=self._toggle_playback
        )
        self.play_button.grid(row=0, column=1, padx=3, sticky=tk.EW)
        self.next_button = ttk.Button(
            player_bar, text="Next", command=lambda: self._step_playback(1)
        )
        self.next_button.grid(row=0, column=2, padx=(3, 0), sticky=tk.EW)
        ttk.Label(
            player_bar, textvariable=self.frame_status, style="Muted.TLabel"
        ).grid(row=1, column=0, columnspan=3, sticky=tk.EW, pady=(5, 0))
        for column in range(3):
            player_bar.columnconfigure(column, weight=1)

        files_frame = ttk.LabelFrame(sidebar, text="Files", padding=(8, 7))
        files_frame.pack(fill=tk.X, pady=(10, 0))
        self.import_button = ttk.Button(
            files_frame, text="Import 1.0 Folders", command=self.import_old_folders
        )
        self.import_button.pack(fill=tk.X)
        self.export_button = ttk.Button(
            files_frame, text="Export Video (AVI)", command=self.export_recording
        )
        self.export_button.pack(fill=tk.X, pady=6)
        ttk.Button(
            files_frame, text="Show My Files", command=self.show_files
        ).pack(fill=tk.X)

        settings = ttk.LabelFrame(
            sidebar, text="Camera settings (live view)", padding=(8, 7)
        )
        settings.pack(fill=tk.X, pady=(10, 0))
        self.settings_frame = settings
        ttk.Label(
            settings,
            text="Ranges and controls are available when the camera is live.",
            wraplength=244,
            style="Muted.TLabel",
        ).pack(anchor=tk.W, padx=3, pady=(0, 5))
        self.settings_rows = ttk.Frame(settings, style="Panel.TFrame")
        self.settings_rows.pack(fill=tk.X)

        self.driver_button = ttk.Button(
            sidebar, text="Install camera driver", command=self.install_driver
        )
        self.driver_button.pack(fill=tk.X, padx=3, pady=(10, 0))

        ttk.Label(
            self.root, textvariable=self.status, style="Status.TLabel", anchor=tk.W
        ).pack(fill=tk.X)

    def _update_sidebar_scrollregion(self, event=None):
        self.sidebar_canvas.configure(
            scrollregion=self.sidebar_canvas.bbox("all")
        )

    def _resize_sidebar_content(self, event):
        self.sidebar_canvas.itemconfigure(
            self.sidebar_window, width=event.width
        )

    def _on_sidebar_mouse_wheel(self, event):
        left = self.sidebar_container.winfo_rootx()
        top = self.sidebar_container.winfo_rooty()
        right = left + self.sidebar_container.winfo_width()
        bottom = top + self.sidebar_container.winfo_height()
        if not (left <= event.x_root < right and top <= event.y_root < bottom):
            return

        steps = int(-event.delta / 120)
        if steps == 0:
            steps = -1 if event.delta > 0 else 1
        self.sidebar_canvas.yview_scroll(steps, "units")
        return "break"

    def _update_controls(self):
        live = self.mode == "live"
        playback = self.mode == "playback"
        has_image = self.current_frames is not None

        self.view_button.configure(state=tk.DISABLED if live else tk.NORMAL)
        self.stop_button.configure(state=tk.NORMAL if self.mode != "idle" else tk.DISABLED)
        self.load_button.configure(state=tk.NORMAL)
        self.load_shot_button.configure(state=tk.NORMAL)
        self.record_button.configure(
            state=(
                tk.NORMAL
                if self.mode in ("idle", "live") and not self.importing
                else tk.DISABLED
            ),
            text="Stop REC" if self.recording is not None else "REC",
            style="Danger.TButton" if self.recording is not None else "Accent.TButton",
        )
        self.shot_button.configure(state=tk.NORMAL if has_image else tk.DISABLED)
        self.fit_button.configure(state=tk.NORMAL if has_image else tk.DISABLED)
        player_state = tk.NORMAL if playback else tk.DISABLED
        self.previous_button.configure(state=player_state)
        self.play_button.configure(state=player_state)
        self.next_button.configure(state=player_state)
        self.import_button.configure(
            state=(
                tk.DISABLED
                if self.importing or self.recording is not None
                else tk.NORMAL
            )
        )
        self.export_button.configure(
            state=tk.NORMAL if playback and not self.exporting else tk.DISABLED
        )
        for control in self.option_controls.values():
            control.configure(state=tk.NORMAL if live else tk.DISABLED)
        self.play_button.configure(
            text="Pause" if playback and not self.playback_paused else "Play"
        )

    def _open_camera(self):
        """Initialize the SDK only when the user selects View or REC."""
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
                "Could not load the bundled camera library. It requires 64-bit "
                "Python 3.11; start the app with \"Run F200 Studio.bat\"."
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

        for label, _, _ in SETTING_SPECS:
            setting = self.option_values.get(label)
            if setting is None:
                continue
            option_range = setting["range"]
            ttk.Label(
                self.settings_rows, text=label, style="Panel.TLabel"
            ).pack(anchor=tk.W, padx=3, pady=(4, 0))
            resolution = option_range.step if option_range.step > 0 else 1
            control = tk.Scale(
                self.settings_rows,
                from_=option_range.min,
                to=option_range.max,
                resolution=resolution,
                orient=tk.HORIZONTAL,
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
            control.pack(fill=tk.X, padx=2)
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

    def install_driver(self):
        """Offer Intel's installer, preparing it without blocking the window."""
        installed = is_driver_installed()
        if not messagebox.askyesno(
            "F200 camera driver",
            "{}\n\nThis opens Intel's official installer. If there is no copy in the "
            "drivers folder, it is first downloaded from Microsoft (42 MB). Windows "
            "will ask for administrator permission.\n\nContinue?".format(
                "The camera driver is already installed. Reinstall it?"
                if installed
                else "The camera driver is not installed on this computer."
            ),
            default=messagebox.NO if installed else messagebox.YES,
            parent=self.root,
        ):
            return

        state = {"percent": None, "setup": None, "error": None}

        def prepare():
            try:
                state["setup"] = prepare_installer(
                    lambda percent: state.update(percent=percent)
                )
            except OSError as exc:
                state["error"] = exc

        self.driver_button.configure(state=tk.DISABLED)
        worker = threading.Thread(target=prepare, daemon=True)
        worker.start()
        self._wait_for_driver(worker, state)

    def _wait_for_driver(self, worker, state):
        if worker.is_alive():
            self.status.set(
                "Preparing the camera driver..."
                if state["percent"] is None
                else "Downloading the camera driver: {}%".format(state["percent"])
            )
            self.root.after(200, lambda: self._wait_for_driver(worker, state))
            return
        self.driver_button.configure(state=tk.NORMAL)
        error = state["error"]
        if error is None:
            try:
                launch_installer(state["setup"])
            except OSError as exc:
                error = exc
        if error is not None:
            self.status.set("The camera driver was not installed.")
            messagebox.showerror("Camera driver", str(error), parent=self.root)
            return
        self.status.set(
            "Finish Intel's installer, reconnect the camera, and then select View."
        )

    def start_view(self):
        if self.mode == "live":
            return
        if not is_driver_installed():
            self.install_driver()
            return
        if self.mode != "idle":
            self.stop()
        try:
            warnings = self._open_camera()
        except (ImportError, OSError) as exc:
            messagebox.showerror(
                "Camera support unavailable",
                "{}\n\nYou can still use Load Video or Load Shot without a camera.".format(
                    exc
                ),
                parent=self.root,
            )
            return
        except self.pyrs.RealsenseError as exc:
            messagebox.showerror(
                "Could not start the F200",
                "{}\n\nCheck that the camera is connected to a USB 3.0 port and that "
                "no other program is using it.".format(exc),
                parent=self.root,
            )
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

    def _ask_new_file(self, title, extension, prefix):
        """Ask only for a name; files are saved in the recordings folder."""
        name = "{}_{}".format(prefix, datetime.now().strftime("%Y%m%d_%H%M%S"))
        message = "Name:"
        while True:
            name = simpledialog.askstring(
                title, message, initialvalue=name, parent=self.root
            )
            if name is None:
                return None
            name = name.strip()
            if name.lower().endswith(extension):
                name = name[: -len(extension)].rstrip()
            path = RECORDINGS_DIR / (name + extension)
            if not name or set(name) & set('<>:"/\\|?*') or not name.isprintable():
                message = 'Enter a name without any of these: < > : " / \\ | ? *'
            elif len(name) > 80:
                message = "Enter a shorter name (up to 80 characters)."
            elif path.exists():
                message = "That name is already in use. Enter another one:"
            else:
                try:
                    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    messagebox.showerror(title, str(exc), parent=self.root)
                    return None
                return path

    def _ask_open_path(self, title, types):
        options = {"initialdir": str(RECORDINGS_DIR)} if RECORDINGS_DIR.is_dir() else {}
        return filedialog.askopenfilename(
            parent=self.root, title=title, filetypes=types, **options
        )

    def show_files(self):
        """Open the recordings folder in File Explorer."""
        try:
            RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(RECORDINGS_DIR))
        except OSError as exc:
            messagebox.showerror("Could not open folder", str(exc), parent=self.root)

    def _finish_recording(self, complete=True):
        """Save the current recording and return a status message."""
        recording, self.recording = self.recording, None
        self.status.set("Saving the recording...")
        self.root.update_idletasks()
        try:
            path = recording.close(complete=complete)
        except OSError as exc:
            messagebox.showerror("Could not save recording", str(exc), parent=self.root)
            return "The recording file was not created."
        if path is None:
            return "Nothing was recorded."
        return "Recording saved to {}.".format(path)

    def toggle_recording(self):
        if self.recording is not None:
            self.status.set(self._finish_recording())
            self._update_controls()
            return

        output_path = self._ask_new_file("New recording", VIDEO_EXTENSION, "F200")
        if output_path is None:
            return

        if self.mode == "idle":
            self.start_view()
            if self.mode != "live":
                return
        try:
            self.recording = RecordingWriter(
                output_path,
                (self.camera.depth_intrinsics.height, self.camera.depth_intrinsics.width),
                fps=30,
                depth_scale=self.depth_scale,
                depth_intrinsics=self.depth_intrinsics,
                camera_options={
                    label: setting["value"]
                    for label, setting in self.option_values.items()
                },
            )
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not start recording", str(exc), parent=self.root)
            return
        self.status.set("Recording {}.".format(output_path))
        self._update_controls()

    def _stop_all(self, complete=True):
        if self.live_after_id is not None:
            self.root.after_cancel(self.live_after_id)
            self.live_after_id = None
        if self.playback_after_id is not None:
            self.root.after_cancel(self.playback_after_id)
            self.playback_after_id = None

        status = "Camera is off."
        if self.recording is not None:
            status = self._finish_recording(complete=complete)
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
        self.status.set(status)
        self.image_canvas.itemconfigure(self._canvas_image, image="")
        self.image_canvas.itemconfigure(
            self._canvas_message,
            text="Camera is off - select View or REC, or Load Video/Shot.",
        )
        self.photo = None
        self._reset_image_view()
        self._update_controls()
        if camera_error is not None:
            messagebox.showerror("Could not stop the F200", str(camera_error), parent=self.root)

    def stop(self):
        if self.mode == "idle":
            return
        self._stop_all(complete=True)

    def _close_player(self):
        if self.player is not None:
            self.player.close()
            self.player = None

    def load_recording(self):
        path = self._ask_open_path("Select a recording", VIDEO_TYPES)
        if path:
            self._open_recording(path)

    def _open_recording(self, path):
        try:
            player = Sequence(path)
        except (KeyError, OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Could not load recording", str(exc), parent=self.root)
            return

        self._stop_all(complete=True)
        self.player = player
        self.playback_frames = player.frame_count
        self.playback_times_ms = self._playback_times(
            player.timestamps_ms, player.frame_count, player.fps
        )
        self.playback_clock_start = None
        self.playback_index = 0
        self.playback_paused = False
        self.depth_scale = player.depth_scale_m_per_unit
        self.depth_intrinsics = player.depth_intrinsics
        self.recorded_camera_options = player.metadata.get("camera_options", {})
        self.mode = "playback"
        status = "Playing {}.".format(player.path)
        if self.depth_intrinsics is None:
            status += " XYZ is unavailable: the recording has no calibration."
        self.status.set(status)
        self._update_controls()
        self._playback_frame()

    def load_shot(self):
        path = self._ask_open_path("Select a shot", SHOT_TYPES)
        if path:
            self._open_shot(path)

    def _open_shot(self, path):
        try:
            shot = Frame(path)
            frames = self._frame_images(shot)
            xyz = shot.get_xyz()
            if xyz is not None:
                frames["XYZ"] = xyz
            if not frames:
                raise ValueError("This shot does not contain any images.")
        except (OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Could not load Shot", str(exc), parent=self.root)
            return

        self._stop_all(complete=True)
        self.current_frames = frames
        self.depth_scale = shot.depth_scale_m_per_unit
        self.depth_intrinsics = shot.depth_intrinsics
        self.recorded_camera_options = shot.metadata.get("camera_options", {})
        self.mode = "shot"
        self.frame_status.set("Shot: {}".format(shot.path.name))
        self.status.set("Loaded shot from {}.".format(shot.path))
        self._reset_image_view()
        self._show_selected_image()
        self._update_controls()

    @staticmethod
    def _frame_images(frame):
        """Return the available images; XYZ is calculated only when shown."""
        images = {
            "RGB": frame.get_rgb(),
            "IR": frame.get_ir(),
            "DepthRaw": frame.get_depth_data(),
            "Depth": frame.get_depth(),
        }
        return {key: image for key, image in images.items() if image is not None}

    def import_old_folders(self):
        """Import 1.0 folders in the background, without changing them."""
        source = filedialog.askdirectory(
            parent=self.root,
            title="Select a 1.0 recording or shot, or a folder that contains them",
            mustexist=True,
        )
        if not source:
            return
        state = {"done": 0, "total": 0, "result": None, "error": None}

        def run():
            try:
                state["result"] = import_folders(
                    source,
                    RECORDINGS_DIR,
                    lambda done, total: state.update(done=done, total=total),
                )
            except OSError as exc:
                state["error"] = exc

        self.importing = True
        self._update_controls()
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self._wait_for_import(worker, state)

    def _wait_for_import(self, worker, state):
        if worker.is_alive():
            self.status.set(
                "Importing {} of {}...".format(state["done"] + 1, state["total"])
                if state["total"]
                else "Looking for recordings and shots..."
            )
            self.root.after(200, lambda: self._wait_for_import(worker, state))
            return
        self.importing = False
        self._update_controls()
        result = state["result"]
        if result is None:
            self.status.set("Nothing was imported.")
            messagebox.showerror("Import", str(state["error"]), parent=self.root)
            return

        summary = "Imported: {}. Already imported: {}. Failed: {}.".format(
            len(result.imported), len(result.already_imported), len(result.failed)
        )
        found = result.imported + result.already_imported
        if not found and not result.failed:
            summary = "No 1.0 recordings or shots were found in that folder."
        self.status.set(summary)
        if len(found) == 1 and not result.failed and self.mode != "live":
            if found[0].suffix == VIDEO_EXTENSION:
                self._open_recording(found[0])
            else:
                self._open_shot(found[0])
            return
        details = "\n".join(
            "{}: {}".format(folder.name, error) for folder, error in result.failed[:8]
        )
        show = messagebox.showwarning if result.failed else messagebox.showinfo
        show("Import", "\n\n".join(filter(None, (summary, details))), parent=self.root)

    def export_recording(self):
        """Export the selected stream of the open recording in the background."""
        if self.mode != "playback":
            return
        source = self.player.path
        stream = self.image_type.get()
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export {} video as".format(stream),
            defaultextension=".avi",
            filetypes=(("AVI video", "*.avi"),),
            initialfile="{}_{}".format(source.stem, stream),
        )
        if not destination:
            return
        state = {"percent": 0, "error": None}

        def export():
            try:
                export_video(
                    source,
                    destination,
                    stream.lower(),
                    lambda percent: state.update(percent=percent),
                )
            except (OSError, ValueError, cv2.error) as exc:
                state["error"] = exc

        self.exporting = True
        self._update_controls()
        worker = threading.Thread(target=export, daemon=True)
        worker.start()
        self._wait_for_export(worker, state, destination)

    def _wait_for_export(self, worker, state, destination):
        if worker.is_alive():
            self.status.set("Exporting video: {}%".format(state["percent"]))
            self.root.after(
                200, lambda: self._wait_for_export(worker, state, destination)
            )
            return
        self.exporting = False
        self._update_controls()
        if state["error"] is not None:
            self.status.set("The video was not exported.")
            messagebox.showerror(
                "Could not export video", str(state["error"]), parent=self.root
            )
            return
        self.status.set("Video exported to {}.".format(destination))

    @staticmethod
    def _playback_times(timestamps, frames, fps):
        """Return when to show each frame, using capture times when usable."""
        times = [timestamps.get(index) for index in range(frames)]
        if None in times or any(
            later < earlier for earlier, later in zip(times, times[1:])
        ):
            return [index * 1000.0 / fps for index in range(frames)]
        return times

    def _next_frame_delay(self):
        """Return the wait in ms that keeps playback at its captured speed."""
        now_ms = time.perf_counter() * 1000.0
        if self.playback_clock_start is None:
            self.playback_clock_start = (
                now_ms - self.playback_times_ms[self.playback_index]
            )
        due_ms = (
            self.playback_clock_start
            + self.playback_times_ms[self.playback_index + 1]
        )
        return max(1, round(due_ms - now_ms))

    def _playback_frame(self):
        self.playback_after_id = None
        if self.mode != "playback" or self.player is None:
            return
        try:
            frame = self.player.get_frame(self.playback_index)
            first_image = self.current_frames is None
            self.current_frames = self._frame_images(frame)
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
            self.playback_after_id = self.root.after(
                self._next_frame_delay(), self._advance_playback
            )
        elif self.playback_index >= self.playback_frames - 1:
            self.playback_paused = True
            self._update_controls()

    def _advance_playback(self):
        self.playback_after_id = None
        if self.mode == "playback" and not self.playback_paused:
            self.playback_index += 1
            elapsed_ms = time.perf_counter() * 1000.0 - self.playback_clock_start
            late_ms = elapsed_ms - self.playback_times_ms[self.playback_index]
            if late_ms > 250:
                # After a stall, such as an open dialog, continue from here.
                self.playback_clock_start += late_ms
            else:
                # Skip overdue frames so slow computers keep the captured speed.
                while (
                    self.playback_index < self.playback_frames - 1
                    and self.playback_times_ms[self.playback_index + 1] <= elapsed_ms
                ):
                    self.playback_index += 1
            self._playback_frame()

    def _toggle_playback(self):
        if self.mode != "playback":
            return
        if self.playback_paused:
            if self.playback_index >= self.playback_frames - 1:
                self.playback_index = 0
            self.playback_paused = False
            self.playback_clock_start = None
            self._playback_frame()
            self._update_controls()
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
            depth = self.current_frames.get("DepthRaw")
            if depth is not None and self.depth_scale and self.depth_intrinsics:
                self.current_frames[key] = xyz_lab_image(
                    depth, self.depth_scale, self.depth_intrinsics
                )
        self.current_image = self.current_frames.get(key)
        if self.current_image is None:
            canvas_width = max(1, self.image_canvas.winfo_width())
            canvas_height = max(1, self.image_canvas.winfo_height())
            self.image_canvas.itemconfigure(self._canvas_image, image="")
            self.image_canvas.itemconfigure(
                self._canvas_message,
                text="{} is not available for this image.".format(key),
            )
            self.image_canvas.coords(
                self._canvas_message, canvas_width / 2, canvas_height / 2
            )
            self.photo = None
            return
        self._render_current_image()

    def _render_current_image(self, event=None):
        if event is not None and event.widget is not self.image_canvas:
            return
        canvas_width = max(1, self.image_canvas.winfo_width())
        canvas_height = max(1, self.image_canvas.winfo_height())
        if self.current_image is None:
            self.image_canvas.coords(
                self._canvas_message, canvas_width / 2, canvas_height / 2
            )
            return

        height, width = self.current_image.shape[:2]
        fit_scale = min(canvas_width / width, canvas_height / height)
        scale = fit_scale * self.zoom_factor
        display_width = max(1, round(width * scale))
        display_height = max(1, round(height * scale))
        display_size = (display_width, display_height)

        if self.current_image.ndim == 2:
            pil_image = Image.fromarray(self.current_image)
        else:
            rgb = cv2.cvtColor(self.current_image, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb)
        if display_size != (width, height):
            pil_image = pil_image.resize(display_size, Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(pil_image)
        max_pan_x = max(0, (display_width - canvas_width) / 2)
        max_pan_y = max(0, (display_height - canvas_height) / 2)
        self.pan_x = max(-max_pan_x, min(max_pan_x, self.pan_x))
        self.pan_y = max(-max_pan_y, min(max_pan_y, self.pan_y))
        self.image_canvas.itemconfigure(self._canvas_message, text="")
        self.image_canvas.itemconfigure(self._canvas_image, image=self.photo)
        self.image_canvas.coords(
            self._canvas_image,
            canvas_width / 2 + self.pan_x,
            canvas_height / 2 + self.pan_y,
        )

    def _on_mouse_wheel(self, event):
        if self.current_image is None or not event.delta:
            return "break"

        canvas_width = max(1, self.image_canvas.winfo_width())
        canvas_height = max(1, self.image_canvas.winfo_height())
        image_height, image_width = self.current_image.shape[:2]
        fit_scale = min(canvas_width / image_width, canvas_height / image_height)
        new_zoom = max(
            1.0,
            min(5.0, self.zoom_factor * (1.2 ** (event.delta / 120.0))),
        )
        if math.isclose(new_zoom, self.zoom_factor):
            return "break"

        if new_zoom == 1.0:
            self.pan_x = 0.0
            self.pan_y = 0.0
        else:
            old_scale = fit_scale * self.zoom_factor
            image_x = (event.x - canvas_width / 2 - self.pan_x) / old_scale
            image_y = (event.y - canvas_height / 2 - self.pan_y) / old_scale
            new_scale = fit_scale * new_zoom
            self.pan_x = event.x - canvas_width / 2 - image_x * new_scale
            self.pan_y = event.y - canvas_height / 2 - image_y * new_scale

        self.zoom_factor = new_zoom
        self._update_zoom_status()
        self._render_current_image()
        return "break"

    def _start_pan(self, event):
        if self.current_image is None or self.zoom_factor <= 1.0:
            return
        self.pan_anchor = (event.x, event.y, self.pan_x, self.pan_y)
        self.image_canvas.configure(cursor="fleur")
        return "break"

    def _drag_pan(self, event):
        if self.pan_anchor is None:
            return
        start_x, start_y, pan_x, pan_y = self.pan_anchor
        self.pan_x = pan_x + event.x - start_x
        self.pan_y = pan_y + event.y - start_y
        self._render_current_image()
        return "break"

    def _end_pan(self, event):
        self.pan_anchor = None
        self.image_canvas.configure(cursor="")
        return "break"

    def _reset_image_view(self):
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.pan_anchor = None
        self._update_zoom_status()
        self._render_current_image()

    def _update_zoom_status(self):
        if math.isclose(self.zoom_factor, 1.0):
            self.zoom_status.set("Fit - 100%")
        else:
            self.zoom_status.set("Zoom - {}%".format(round(self.zoom_factor * 100)))

    def save_shot(self):
        if self.current_frames is None or self.current_image is None:
            return
        # Keep the frame shown when Shot was selected while the dialog is open.
        frames = self.current_frames
        frame_index = self.playback_index if self.mode == "playback" else None
        destination = self._ask_new_file("New shot", SHOT_EXTENSION, "Shot")
        if destination is None:
            return

        try:
            depth = frames.get("DepthRaw")
            if "RGB" not in frames or "IR" not in frames or depth is None:
                raise ValueError("The displayed frame is missing a required stream.")
            images = {"rgb": frames["RGB"], "ir": frames["IR"], "depth": depth}
            xyz = frames.get("XYZ")
            if xyz is None and self.depth_scale and self.depth_intrinsics:
                xyz = xyz_lab_image(depth, self.depth_scale, self.depth_intrinsics)
            if xyz is not None:
                images["xyz"] = xyz

            height, width = depth.shape
            save_shot(
                destination,
                images,
                {
                    "created_at": datetime.now().astimezone().isoformat(
                        timespec="seconds"
                    ),
                    "width": width,
                    "height": height,
                    "depth_scale_m_per_unit": self.depth_scale,
                    "depth_intrinsics": self.depth_intrinsics,
                    "camera_options": self.option_values_as_json(),
                    "frame_index": frame_index,
                },
            )
        except (OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Could not save Shot", str(exc), parent=self.root)
            return
        self.status.set("Shot saved to {}.".format(destination))

    def option_values_as_json(self):
        if self.mode in ("playback", "shot"):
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
