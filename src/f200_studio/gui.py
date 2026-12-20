"""Desktop application for viewing and recording an Intel RealSense F200.

``F200App`` is the window: it connects the widgets in ``ui`` with the classes that
do the work (``LiveCamera``, ``RecordingWriter``, and ``Player``). The camera and
its driver are only needed after selecting Start camera or Record.
"""

import ctypes
import os
import sys
import time
import tkinter as tk
from collections import deque
from dataclasses import replace
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image

from . import __version__, i18n
from .api import Frame, open_file
from .camera_settings import SETTINGS_BY_KEY
from .convert import export_video, import_folders
from .driver import is_driver_installed, launch_installer, prepare_installer
from .i18n import tr, tr_error
from .live_camera import FPS, HEIGHT, WIDTH, CameraError, CameraSupportError, LiveCamera
from .depth_view import DepthView
from .measure import DistanceTracker
from .player import Player
from .preferences import Preferences
from .recording import RecordingWriter
from .storage import SHOT_EXTENSION, VIDEO_EXTENSION, save_shot
from .ui.background_task import BackgroundTask
from .ui.camera_panel import CameraPanel
from .ui.control_bars import LiveBar, PlaybackBar, format_time
from .ui.image_view import IMAGE_TYPES, ImageView, image_type_label
from .ui.menu_bar import MenuBar
from .ui.save_dialog import SaveDialog
from .ui.theme import BACKGROUND, Theme
from .ui.view_options import CloudChoice, ViewOptions
from .ui.widgets import Tooltip

# Recordings stay with the app, so its folder can be moved as a whole.
RECORDINGS_DIR = Path(__file__).resolve().parents[2] / "recordings"
# For example, "F200 Studio 2.0".
APP_TITLE = "F200 Studio {}".format(".".join(__version__.split(".")[:2]))

# Time to draw one image without delaying the recording of the next one.
MAX_DRAW_S = 0.012
MARKER_COLORS = {"nearest": "#ff9f43", "farthest": "#4aa8ff"}


class Mode(Enum):
    """What the window is showing."""

    IDLE = auto()
    LIVE = auto()
    PLAYBACK = auto()
    SHOT = auto()


class F200App:
    """The main window and the commands of its menus, buttons, and keys."""

    def __init__(self, root, preferences=None):
        self.root = root
        self.preferences = preferences or Preferences()
        i18n.set_language(self.preferences.language)
        self.theme = Theme(root)
        self.px = self.theme.px

        # What is open. Only one of camera and player exists at a time.
        self.mode = Mode.IDLE
        self.camera = None  # LiveCamera
        self.recording = None  # RecordingWriter
        self.player = None  # Player
        self.frame = None  # Frame shown now
        self.file_name = None
        self.file_options = {}  # Camera settings saved in the open file

        # Work in progress.
        self.save_dialog = None
        self.frozen = False  # Keeps the image still while a shot is saved.
        self.preparing_driver = False
        self.importing = False
        self.exporting = False
        self._uses_color_camera = False  # Whether the view shows its colors.
        self._cloud_is_reduced = False  # Shown with fewer points while it moves.
        self._live_after_id = None
        self._last_draw_s = 0.0
        self._live_times = deque(maxlen=31)  # To calculate the frames per second.

        # Real distances shown over the image.
        self.distances = DistanceTracker()
        self.nearest_visible = tk.BooleanVar()
        self.farthest_visible = tk.BooleanVar()
        self.pointer_visible = tk.BooleanVar()

        # How depth and the point cloud are shown.
        self.depth_view = DepthView()
        self.cloud_choice = CloudChoice()

        # Choices shared by several widgets.
        self.image_type = tk.StringVar(value=IMAGE_TYPES[0])
        self.language = tk.StringVar(value=self.preferences.language)
        self.panel_visible = tk.BooleanVar(value=self.preferences.show_panel)
        self.status = tk.StringVar()

        self._set_window_size()
        self._build()
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ----- Window -----

    def _set_window_size(self):
        root, px = self.root, self.px
        width = min(px(1180), root.winfo_screenwidth() - px(40))
        height = min(px(780), root.winfo_screenheight() - px(100))
        root.geometry("{}x{}".format(width, height))
        root.minsize(min(width, px(1120)), min(height, px(520)))

    def _build(self):
        """Create every widget in the current language."""
        for child in self.root.winfo_children():
            child.destroy()
        px = self.px
        MenuBar(self.root, self).pack(fill=tk.X)
        ttk.Label(
            self.root, textvariable=self.status, style="Muted.TLabel",
            padding=(px(12), px(6)),
        ).pack(side=tk.BOTTOM, fill=tk.X)
        body = ttk.Frame(self.root, style="Back.TFrame")
        body.pack(fill=tk.BOTH, expand=True, padx=px(8), pady=px(8))

        self.panel = CameraPanel(
            body, px, self.toggle_camera, self._change_setting, self.restore_settings
        )
        self.workspace = workspace = ttk.Frame(body, style="Back.TFrame")
        workspace.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        self._build_image_tabs(workspace)
        self.view_options = ViewOptions(
            workspace, px, self.depth_view, self.cloud_choice,
            (
                (tr("Nearest"), "C", self.nearest_visible),
                (tr("Farthest"), "L", self.farthest_visible),
                (tr("Distance at the pointer"), "D", self.pointer_visible),
            ),
            on_measure=self.update_measurements,
            on_change=self.show_selected_image,
            on_look=lambda name: self.view.look_from(name),
        )
        self.view_options.pack(fill=tk.X, pady=(0, px(6)))
        self.bar_area = ttk.Frame(workspace, style="Back.TFrame")
        self.bar_area.pack(side=tk.BOTTOM, fill=tk.X)
        self.live_bar = LiveBar(
            self.bar_area, px, self.toggle_recording, self.take_shot
        )
        self.playback_bar = PlaybackBar(
            self.bar_area, px, self.toggle_playback, self.step_playback,
            lambda position: self.player.seek(position),
            lambda: self.player.end_seek(),
            self.take_shot,
        )
        self.view = ImageView(
            workspace, px, self._show_zoom, self.center_window, self._show_pointer
        )
        self.view.pack(fill=tk.BOTH, expand=True)

        if self.panel_visible.get():
            self._pack_panel()
        self._show_zoom(1.0)
        self._mode_changed()
        self.show_selected_image()

    def _build_image_tabs(self, workspace):
        px = self.px
        tabs = ttk.Frame(workspace, style="Back.TFrame")
        tabs.pack(fill=tk.X, pady=(0, px(6)))
        for number, key in enumerate(IMAGE_TYPES, 1):
            tab = ttk.Radiobutton(
                tabs, text=image_type_label(key), value=key, style="Tab.TRadiobutton",
                variable=self.image_type, command=self.show_selected_image,
            )
            tab.pack(side=tk.LEFT, padx=(0, px(4)))
            Tooltip([tab], tr("Key {}", number))
        fit = ttk.Button(tabs, text=tr("Fit"), command=self.fit_image)
        fit.pack(side=tk.RIGHT)
        Tooltip(
            [fit],
            tr(
                "Show everything again (F). Use the wheel to zoom and drag with the "
                "right button to move. In 3D, drag with the left button to turn."
            ),
        )
        self.zoom_label = ttk.Label(tabs, style="Muted.TLabel", background=BACKGROUND)
        self.zoom_label.pack(side=tk.RIGHT, padx=px(10))

    def _mode_changed(self):
        """Show the panel and the bar that apply to the current mode."""
        if self.mode is Mode.LIVE:
            self.panel.show_live(self.camera)
        elif self.mode is Mode.IDLE:
            self.panel.show_hint()
        else:
            self.panel.show_file(self.file_options)

        self.live_bar.pack_forget()
        self.playback_bar.pack_forget()
        if self.mode is Mode.LIVE:
            self.live_bar.pack(fill=tk.X, pady=(self.px(6), 0))
        elif self.mode is Mode.PLAYBACK:
            self.playback_bar.pack(fill=tk.X, pady=(self.px(6), 0))
        else:
            # An empty frame keeps its last size unless it is reset.
            self.bar_area.configure(height=1)
        self._update_controls()

    def _update_controls(self):
        """Show the state of the recording or the playback."""
        recording = self.recording is not None
        self.live_bar.update_state(recording, self.can_record)
        self._update_live_status()
        if self.player is not None:
            self.playback_bar.update_state(self.player)
            if self.player.paused and self._cloud_is_reduced:
                self.show_selected_image()  # Now with every point.
        title = APP_TITLE
        if recording:
            title = "\u25cf {} - {}".format(tr("RECORDING"), title)
        elif self.file_name:
            title = "{} - {}".format(self.file_name, title)
        self.root.title(title)

    def _bind_keys(self):
        bind = self.root.bind
        bind("<ButtonPress-1>", self._end_typing)
        bind("<Control-o>", lambda event: self.open_dialog())
        bind("<Control-e>", lambda event: self.export_recording())
        bind("<F1>", lambda event: self.show_shortcuts())
        # A focused button uses the space bar itself.
        self._bind_key(
            "<space>", self.toggle_playback, "TButton", "TRadiobutton", "TCheckbutton"
        )
        self._bind_key("<Left>", lambda: self.step_playback(-1))
        self._bind_key("<Right>", lambda: self.step_playback(1))
        for key, action in (
            ("r", self.toggle_recording),
            ("s", self.take_shot),
            ("f", self.fit_image),
            ("p", self.toggle_panel),
            ("c", lambda: self._toggle_measurement(self.nearest_visible)),
            ("l", lambda: self._toggle_measurement(self.farthest_visible)),
            ("d", lambda: self._toggle_measurement(self.pointer_visible)),
        ):
            self._bind_key("<{}>".format(key), action)
            self._bind_key("<{}>".format(key.upper()), action)
        for number, key in enumerate(IMAGE_TYPES, 1):
            self._bind_key(
                "<Key-{}>".format(number), lambda key=key: self.select_image(key)
            )
        self.root.bind_all(
            "<MouseWheel>", lambda event: self.panel.on_mouse_wheel(event), add="+"
        )

    def _end_typing(self, event):
        """Accept the number being typed when something else is clicked."""
        focused = self.root.focus_get()
        if isinstance(focused, tk.Entry) and event.widget is not focused:
            self.root.focus_set()

    def _bind_key(self, key, action, *ignored_widgets):
        """Run an action, unless the focused widget uses that key itself."""
        ignored_widgets += ("Entry",)  # All the keys are used to type.

        def run(event):
            if event.state & 0x20004:  # Ctrl or Alt combinations
                return None
            focused = self.root.focus_get()
            if focused is not None and focused.winfo_class() in ignored_widgets:
                return None
            action()
            return "break"

        self.root.bind(key, run)

    def _pack_panel(self):
        self.panel.pack(
            side=tk.LEFT, fill=tk.Y, padx=(0, self.px(8)), before=self.workspace
        )

    def update_panel_visibility(self):
        visible = self.panel_visible.get()
        if visible:
            self._pack_panel()
        else:
            self.panel.pack_forget()
        self.preferences.show_panel = visible
        self.preferences.save()

    def toggle_panel(self):
        self.panel_visible.set(not self.panel_visible.get())
        self.update_panel_visibility()

    def change_language(self):
        self.preferences.language = self.language.get()
        self.preferences.save()
        i18n.set_language(self.preferences.language)
        self.status.set("")
        # Wait until the menu that requested the change has closed.
        self.root.after_idle(self._build)

    def show_shortcuts(self):
        rows = (
            ("Ctrl+O", tr("Open a recording or shot")),
            ("R", tr("Start or stop recording")),
            ("S", tr("Take a shot")),
            (tr("Space"), tr("Play or pause")),
            ("\u2190  \u2192", tr("Previous or next frame")),
            ("1 - 4", tr("Change the image type")),
            ("C", tr("Show the nearest point")),
            ("L", tr("Show the farthest point")),
            ("D", tr("Show the distance at the pointer")),
            ("F", tr("Fit image to window")),
            ("P", tr("Show or hide the camera panel")),
            ("Ctrl+E", tr("Export the recording as video")),
        )
        messagebox.showinfo(
            tr("Keyboard shortcuts"),
            "\n".join("{}:  {}".format(key, text) for key, text in rows),
            parent=self.root,
        )

    def show_about(self):
        messagebox.showinfo(
            tr("About F200 Studio"),
            "F200 Studio {}\n\n{}\n\n"
            "https://github.com/DortegaDC/realsense-f200-studio".format(
                __version__, tr("Viewer and recorder for the Intel RealSense F200.")
            ),
            parent=self.root,
        )

    def _show_error(self, title, error):
        messagebox.showerror(title, tr_error(error), parent=self.root)

    def close(self):
        if self.save_dialog is not None or self.frozen:
            return  # Name or discard what was captured first.
        self.close_source()
        self.root.destroy()

    # ----- Image -----

    def _show_frame(self, frame):
        self.frame = frame
        self.show_selected_image()

    def show_selected_image(self):
        """Show the selected image type of the current frame."""
        self._cloud_is_reduced = False
        key = self.image_type.get()
        self._show_view_options(key)
        if self.frame is None:
            self.view.show_message(
                tr("Start the camera or open a recording or shot (Ctrl+O).")
            )
            return
        if key == "3D":
            self._show_cloud()
            return
        # Depth colors are calculated here, only when they are shown.
        image = {
            "RGB": lambda: self._camera_image("rgb", self.frame.get_rgb()),
            "IR": lambda: self._camera_image("ir", self.frame.get_ir()),
            "Depth": lambda: self.frame.get_depth(self.depth_view),
        }[key]()
        if image is None:
            self.view.show_message(
                tr("{} is not available for this image.", image_type_label(key))
            )
        else:
            self.view.show(image)
        self._show_measurements()

    def _camera_image(self, stream, image):
        """Add the contour lines to a camera image when they are selected."""
        if not self.depth_view.contours:
            return image
        marked = self.frame.draw_contours(stream, self.depth_view)
        return image if marked is None else marked

    def _show_view_options(self, key):
        """Show the options of the selected image type, and the color scale."""
        frame = self.frame
        measurable = frame is not None and frame.can_measure
        colorings = frame.point_cloud_colorings if measurable else ()
        self.view_options.update_state(
            key, colorings, can_measure=frame is None or self._can_mark_image()
        )
        coloring = self.cloud_choice.usable(colorings) if key == "3D" else None
        uses_color_camera = key == "RGB" or coloring == "image"
        if uses_color_camera and not self._uses_color_camera:
            self.panel.open_color_section()
        self._uses_color_camera = uses_color_camera
        in_colors = key == "Depth" or coloring == "distance"
        self.view.set_scale(
            self.depth_view.range_of(
                frame.get_depth_data(), frame.depth_scale_m_per_unit
            )
            if measurable and in_colors
            else None
        )

    def _show_cloud(self):
        """Show the current frame as a point cloud."""
        frame = self.frame
        if not frame.can_measure:
            self.view.show_message(
                tr("{} is not available for this image.", image_type_label("3D"))
            )
            return
        # A quarter of the points is enough while the image is moving.
        moving = self.mode is Mode.LIVE or (
            self.player is not None and not self.player.paused
        )
        self._cloud_is_reduced = moving
        self.view.show_cloud(
            frame.get_point_cloud(
                self.cloud_choice.usable(frame.point_cloud_colorings),
                self.depth_view,
                step=2 if moving else 1,
            )
        )
        self._show_measurements()

    def select_image(self, key):
        self.image_type.set(key)
        self.show_selected_image()

    def fit_image(self):
        self.view.reset_view()

    def _show_zoom(self, zoom):
        self.zoom_label.configure(text="{} %".format(round(zoom * 100)))

    # ----- Real distances -----

    def _can_mark_image(self):
        """Return whether depth points can be located in the selected image."""
        if self.frame is None or not self.frame.can_measure:
            return False
        return self.image_type.get() != "RGB" or self.frame.can_measure_color

    def _show_measurements(self):
        """Measure the current frame again and show the distances."""
        markers = []
        if self.distances.active and self._can_mark_image():
            names = {"nearest": tr("Nearest"), "farthest": tr("Farthest")}
            for name, found in self.distances.measure(self.frame).items():
                if found is None:
                    continue
                position = (found.x, found.y)
                if self.image_type.get() == "RGB":
                    position = self.frame.color_position(found)
                if position is not None:
                    text = "{} {:.0f} mm".format(names[name], found.distance_mm)
                    markers.append((*position, text, MARKER_COLORS[name]))
        self.view.set_markers(markers)
        self._show_pointer()

    def _show_pointer(self):
        """Show the distance to what is under the mouse pointer."""
        text = None
        if self.pointer_visible.get() and self._can_mark_image():
            pixel = self.view.pointed_pixel()
            if pixel is not None:
                in_color = self.image_type.get() == "RGB"
                measure = self.frame.measure_color if in_color else self.frame.measure
                found = measure(*pixel)
                text = (
                    tr("No depth here")
                    if found is None
                    else "{:.0f} mm".format(found.distance_mm)
                )
        self.view.set_pointer_text(text)

    def update_measurements(self):
        """Apply the options that show distances."""
        self.distances.show_nearest = self.nearest_visible.get()
        self.distances.show_farthest = self.farthest_visible.get()
        self._show_measurements()

    def _toggle_measurement(self, variable):
        variable.set(not variable.get())
        self.update_measurements()

    def center_window(self, x, y):
        """Look at the distance of the pixel that was clicked."""
        if self.image_type.get() in ("Depth", "3D") and self._can_mark_image():
            found = self.frame.measure(x, y)
            if found is not None and self.view_options.center_window(found.depth_mm):
                self.show_selected_image()

    # ----- Opening and closing what is shown -----

    def close_source(self, complete=True):
        """Stop the camera or close the file, and return to the idle window.

        A recording in progress is then named or discarded. ``complete`` is False
        when the camera failed.
        """
        if self.mode is Mode.IDLE:
            return
        if self._live_after_id is not None:
            self.root.after_cancel(self._live_after_id)
            self._live_after_id = None
        camera, self.camera = self.camera, None
        player, self.player = self.player, None
        recording, self.recording = self.recording, None
        self.mode = Mode.IDLE
        self.frame = None
        self.file_name = None
        self.file_options = {}
        self.status.set("")

        if player is not None:
            player.close()
        self.fit_image()
        self.show_selected_image()
        self._mode_changed()
        if camera is not None:
            try:
                camera.close()
            except CameraError as exc:
                self._show_error(tr("Could not stop the camera"), exc)
        if recording is not None:
            self._finish_recording(recording, complete)

    def open_dialog(self):
        options = {"initialdir": str(self.save_folder)}
        both = "*{} *{}".format(VIDEO_EXTENSION, SHOT_EXTENSION)
        path = filedialog.askopenfilename(
            parent=self.root,
            title=tr("Open a recording or shot"),
            filetypes=(
                (tr("Recordings and shots"), both),
                (tr("Recordings"), "*" + VIDEO_EXTENSION),
                (tr("Shots"), "*" + SHOT_EXTENSION),
            ),
            **options,
        )
        if path:
            self.open_path(path)

    def open_path(self, path):
        """Open a recording or a shot, depending on what the file contains."""
        try:
            content = open_file(path)
        except (KeyError, OSError, ValueError, cv2.error) as exc:
            self._show_error(tr("Could not open the file"), exc)
            return

        self.close_source()
        options = content.metadata.get("camera_options")
        self.file_options = options if isinstance(options, dict) else {}
        self.file_name = content.path.name
        self.preferences.add_recent(content.path)
        self.status.set(self._describe_file(content))
        if isinstance(content, Frame):
            self.mode = Mode.SHOT
            self._mode_changed()
            self._show_frame(content)
        else:
            self.mode = Mode.PLAYBACK
            self.player = Player(
                content, self.root, self._show_playback_frame, self._update_controls,
                lambda exc: self._show_error(tr("Playback error"), exc),
            )
            self._mode_changed()
            self.player.play()

    @staticmethod
    def _describe_file(content):
        """Return the path, the version that created a file, and what it lacks."""
        parts = [tr("Opened: {}", content.path)]
        software = content.metadata.get("software")
        if not software and content.metadata.get("format_version", 1) == 1:
            software = "F200 Studio 1.0"
        if software:
            parts.append(tr("Created with {}.", software))
        if content.depth_intrinsics is None:
            parts.append(tr(
                    "The file has no calibration: the 3D shape is approximate."
                ))
        return "  ".join(parts)

    # ----- Playback -----

    def _show_playback_frame(self, frame):
        self._show_frame(frame)
        self.playback_bar.update_state(self.player)

    def toggle_playback(self):
        if self.player is not None:
            self.player.toggle()

    def step_playback(self, frames):
        if self.player is not None:
            self.player.step(frames)

    # ----- Camera -----

    def toggle_camera(self):
        if self.camera is None:
            self.start_camera()
        else:
            self.close_source()

    def start_camera(self):
        """Start the camera and return whether its image is being shown.

        An open file stays open if the camera cannot be started.
        """
        if self.camera is not None:
            return True
        if not is_driver_installed():
            self.install_driver()
            return False
        status = self.status.get()
        self.status.set(tr("Starting the camera..."))
        self.root.update_idletasks()
        try:
            camera = LiveCamera()
        except CameraSupportError as exc:
            self.status.set(status)
            self._show_error(tr("Camera support unavailable"), exc)
            return False
        except CameraError as exc:
            self.status.set(status)
            advice = tr(
                "Check that the camera is connected to a USB 3.0 port and that no "
                "other program is using it. If it worked before, unplug it and plug "
                "it in again."
            )
            self._show_error(
                tr("Could not start the camera"), "{}\n\n{}".format(advice, exc)
            )
            return False

        self.close_source()
        self.camera = camera
        self.mode = Mode.LIVE
        self._live_times.clear()
        self.status.set(tr("Camera started."))
        self._mode_changed()
        if self.camera.warnings:
            messagebox.showwarning(
                tr("Camera settings"),
                "\n".join(
                    "{}: {}".format(tr(SETTINGS_BY_KEY[key].label), error)
                    for key, error in self.camera.warnings
                ),
                parent=self.root,
            )
        self._schedule_live_frame()
        return True

    def _schedule_live_frame(self):
        # The short wait lets the window handle clicks between two images.
        self._live_after_id = self.root.after(1, self._show_live_frame)

    def _show_live_frame(self):
        """Show and record the next camera image."""
        self._live_after_id = None
        try:
            frame = self.camera.read()
            if self.recording is not None:
                self.recording.write(
                    frame.get_rgb(), frame.get_ir(), frame.get_depth_data()
                )
        except (CameraError, OSError, ValueError, cv2.error) as exc:
            self.close_source(complete=False)
            self._show_error(tr("Camera error"), exc)
            return
        if not self.frozen and not self._must_skip_drawing():
            started_at = time.perf_counter()
            self._show_frame(frame)
            self._last_draw_s = time.perf_counter() - started_at
            # Otherwise, changes in the window would take one image per step.
            self.root.update_idletasks()
        self._live_times.append(time.perf_counter())
        self._update_live_status()
        self._schedule_live_frame()

    def _must_skip_drawing(self):
        """Return whether to only record this image, after one slow to draw.

        Otherwise, showing 3D could make the recording lose images.
        """
        slow = self.recording is not None and self._last_draw_s > MAX_DRAW_S
        self._last_draw_s = 0.0
        return slow

    def _update_live_status(self):
        """Show the recording time, or the frames per second."""
        if self.recording is None:
            self.view.set_recording(None)
            text = ""
            if len(self._live_times) > 5:
                seconds = self._live_times[-1] - self._live_times[0]
                rate = (len(self._live_times) - 1) / seconds
                text = tr("{} frames/s", round(rate))
        else:
            elapsed_ms = (time.perf_counter() - self.recording.started_at) * 1000
            text = format_time(elapsed_ms)
            dot = "\u25cf" if int(elapsed_ms / 500) % 2 == 0 else "\u25cb"  # Blinks.
            self.view.set_recording("{}  {}  {}".format(dot, tr("RECORDING"), text))
        self.live_bar.set_status(text)

    def _change_setting(self, key, value):
        label = tr(SETTINGS_BY_KEY[key].label)
        try:
            self.camera.change_setting(key, value)
            self.status.set("{}: {:g}".format(label, value))
        except CameraError as exc:
            self.status.set(tr("{} was not changed: {}", label, exc))
        self._settings_changed()

    def restore_settings(self):
        if self.camera is None:
            return
        self.panel.cancel_changes()
        failed = self.camera.restore_settings()
        names = ", ".join(tr(SETTINGS_BY_KEY[key].label) for key in failed)
        self.status.set(
            tr("Not restored: {}", names)
            if failed
            else tr("Default settings restored.")
        )
        self._settings_changed()

    def _settings_changed(self):
        self.panel.refresh()
        if self.recording is not None:
            self.recording.camera_options = self.camera.setting_values()

    # ----- Recordings and shots -----

    @property
    def can_record(self):
        return not self.importing

    @property
    def can_take_shot(self):
        return self.view.image is not None and not self.frozen

    def toggle_recording(self):
        """Start recording at once; the name is requested when it stops."""
        if not self.can_record or self.save_dialog is not None:
            return
        if self.recording is not None:
            recording, self.recording = self.recording, None
            self._update_controls()
            self._finish_recording(recording)
            return

        if not self.start_camera():
            return
        name = self._default_name(tr("Recording")) + VIDEO_EXTENSION
        try:
            RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
            self.recording = RecordingWriter(
                RECORDINGS_DIR / name,
                (HEIGHT, WIDTH),
                fps=FPS,
                depth_scale=self.camera.depth_scale,
                depth_intrinsics=self.camera.depth_intrinsics,
                camera_options=self.camera.setting_values(),
                color_alignment=self.camera.color_alignment,
            )
        except (OSError, ValueError) as exc:
            self._show_error(tr("Could not start the recording"), exc)
            return
        self.status.set(tr("Recording. You can name the file when you stop."))
        self._update_controls()

    def _finish_recording(self, recording, complete=True):
        """Name and save a stopped recording, or discard it."""
        if not recording.frames_written:
            recording.discard()
            self.status.set(tr("Nothing was recorded."))
            return
        path = self._ask_name(
            tr("Save recording"),
            tr("Recording"),
            VIDEO_EXTENSION,
            details=tr(
                "Duration: {}   Frames: {}",
                format_time(recording.duration_ms),
                recording.frames_written,
            ),
            confirm_discard=tr(
                "Discard this recording? It cannot be recovered afterwards."
            ),
        )
        if path is None:
            recording.discard()
            self.status.set(tr("Recording discarded."))
            return
        self.status.set(tr("Saving the recording..."))
        self.root.update_idletasks()
        try:
            recording.close(complete=complete, output_path=path)
        except OSError as exc:
            self.status.set(tr("The recording file was not created."))
            self._show_error(tr("Could not save the recording"), exc)
            return
        self.preferences.add_recent(path)
        self.status.set(tr("Recording saved: {}", path.name))
        self.view.show_notice(tr("Recording saved"))

    def take_shot(self):
        """Keep the image shown now, and then ask for its name."""
        if not self.can_take_shot:
            return
        frame = self.frame
        preview = self.view.image
        options = self.camera.setting_values() if self.camera else self.file_options
        # The image stays still while the dialog is open. A recording in
        # progress continues in the background.
        self.frozen = True
        player = self.player
        resume = player is not None and not player.paused
        if resume:
            player.pause()

        def ask():
            try:
                self._save_shot(frame, preview, options)
            finally:
                self.frozen = False
                if resume and self.player is player:
                    player.play()

        self.view.flash(then=ask)

    def _save_shot(self, frame, preview, camera_options):
        """Name and save a frame, or discard it."""
        created_at = datetime.now().astimezone().isoformat(timespec="seconds")
        path = self._ask_name(
            tr("Save shot"), tr("Shot"), SHOT_EXTENSION, image=preview
        )
        if path is None:
            self.status.set(tr("Shot discarded."))
            return
        images = {
            "rgb": frame.get_rgb(),
            "ir": frame.get_ir(),
            "depth": frame.get_depth_data(),
        }
        try:
            if any(image is None for image in images.values()):
                raise ValueError(
                    "The image does not include color, infrared, and depth."
                )
            if frame.has_xyz:
                images["xyz"] = frame.get_xyz()
            path.parent.mkdir(parents=True, exist_ok=True)
            save_shot(
                path,
                images,
                {
                    "created_at": created_at,
                    "width": frame.width,
                    "height": frame.height,
                    "depth_scale_m_per_unit": frame.depth_scale_m_per_unit,
                    "depth_intrinsics": frame.depth_intrinsics,
                    "color_alignment": frame.metadata.get("color_alignment"),
                    "camera_options": camera_options,
                    "frame_index": frame.index,
                },
            )
        except (OSError, ValueError, cv2.error) as exc:
            self._show_error(tr("Could not save the shot"), exc)
            return
        self.preferences.add_recent(path)
        self.status.set(tr("Shot saved: {}", path.name))
        self.view.show_notice(tr("Shot saved"))

    @staticmethod
    def _default_name(prefix):
        return "{}_{}".format(prefix, datetime.now().strftime("%Y%m%d_%H%M%S"))

    def _ask_name(self, title, prefix, extension, image=None, **options):
        """Return the path for something already captured, or None to discard it."""
        if image is not None:
            if image.ndim == 3:
                image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(image)
        self.save_dialog = SaveDialog(
            self.root, title, self._default_name(prefix), self.save_folder, extension,
            image=image, px=self.px, **options,
        )
        self.root.wait_window(self.save_dialog)
        path, self.save_dialog = self.save_dialog.path, None
        if path is not None:
            self._remember_folder(path.parent)
        return path

    @property
    def save_folder(self):
        """The last folder used to save, while it exists, or the app's own one."""
        chosen = self.preferences.save_folder
        if chosen and Path(chosen).is_dir():
            return Path(chosen)
        try:
            RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # The dialog then asks for another folder.
        return RECORDINGS_DIR

    def _remember_folder(self, folder):
        # The app's own folder is not stored, because the app can be moved.
        own = folder.resolve() == RECORDINGS_DIR.resolve()
        self.preferences.save_folder = "" if own else str(folder)
        self.preferences.save()

    def show_files(self):
        """Open the folder where files are saved in File Explorer."""
        try:
            os.startfile(str(self.save_folder))
        except OSError as exc:
            self._show_error(tr("Could not open the folder"), exc)

    # ----- Work in the background -----

    def install_driver(self):
        """Offer Intel's installer, downloading it if necessary."""
        if self.preparing_driver:
            return
        installed = is_driver_installed()
        question = (
            tr("The camera driver is already installed. Reinstall it?")
            if installed
            else tr("The camera driver is not installed on this computer.")
        )
        explanation = tr(
            "This opens Intel's official installer. If there is no copy in the "
            "drivers folder, it is first downloaded from Microsoft (42 MB). "
            "Windows will ask for administrator permission.\n\nContinue?"
        )
        if not messagebox.askyesno(
            tr("Camera driver"),
            "{}\n\n{}".format(question, explanation),
            default=messagebox.NO if installed else messagebox.YES,
            parent=self.root,
        ):
            return

        def show_progress(percent=None):
            self.status.set(
                tr("Preparing the camera driver...")
                if percent is None
                else tr("Downloading the camera driver: {}%", percent)
            )

        def finish(setup):
            self.preparing_driver = False
            try:
                launch_installer(setup)
            except OSError as exc:
                fail(exc)
                return
            self.status.set(
                tr(
                    "Finish Intel's installer, reconnect the camera, and then select "
                    "Start camera."
                )
            )

        def fail(error):
            self.preparing_driver = False
            self.status.set(tr("The camera driver was not installed."))
            self._show_error(tr("Camera driver"), error)

        self.preparing_driver = True
        BackgroundTask(self.root, prepare_installer, show_progress, finish, fail)

    @property
    def can_import(self):
        return not self.importing and self.recording is None

    def import_old_folders(self):
        """Convert 1.0 folders to files, without changing the folders."""
        if not self.can_import:
            return
        source = filedialog.askdirectory(
            parent=self.root,
            title=tr(
                "Select a 1.0 recording or shot, or a folder that contains them"
            ),
            mustexist=True,
        )
        if not source:
            return

        def show_progress(done=0, total=0):
            self.status.set(
                tr("Importing {} of {}...", done + 1, total)
                if total
                else tr("Looking for recordings and shots...")
            )

        def finish(result):
            self._set_importing(False)
            self._show_import_result(result)

        def fail(error):
            self._set_importing(False)
            self.status.set(tr("Nothing was imported."))
            self._show_error(tr("Import"), error)

        self._set_importing(True)
        BackgroundTask(
            self.root,
            lambda report: import_folders(source, RECORDINGS_DIR, report),
            show_progress, finish, fail,
        )

    def _set_importing(self, importing):
        self.importing = importing
        self._update_controls()

    def _show_import_result(self, result):
        """Open a single imported file, or summarize the import."""
        found = result.imported + result.already_imported
        if found or result.failed:
            summary = tr(
                "Imported: {}. Already imported: {}. Failed: {}.",
                len(result.imported),
                len(result.already_imported),
                len(result.failed),
            )
        else:
            summary = tr("No 1.0 recordings or shots were found in that folder.")
        self.status.set(summary)
        if len(found) == 1 and not result.failed and self.camera is None:
            self.open_path(found[0])
            return
        details = [
            "{}: {}".format(folder.name, tr_error(error))
            for folder, error in result.failed[:8]
        ]
        show = messagebox.showwarning if result.failed else messagebox.showinfo
        text = summary if not details else summary + "\n\n" + "\n".join(details)
        show(tr("Import"), text, parent=self.root)

    @property
    def can_export(self):
        return self.player is not None and not self.exporting

    def export_recording(self):
        """Export the selected image type of the open recording as a video."""
        if not self.can_export:
            return
        source = self.player.sequence.path
        stream = self.image_type.get()
        if stream == "3D":
            self.view.show_notice(
                tr("Select another image to export it as video"), good=False
            )
            return
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title=tr("Export video: {}", image_type_label(stream)),
            defaultextension=".avi",
            filetypes=((tr("AVI video"), "*.avi"),),
            initialfile="{}_{}".format(source.stem, stream),
        )
        if not destination:
            return

        def finish(result):
            self.exporting = False
            self.status.set(tr("Video exported: {}", destination))

        def fail(error):
            self.exporting = False
            self.status.set(tr("The video was not exported."))
            self._show_error(tr("Could not export the video"), error)

        self.exporting = True
        # A copy, because the options can change during the export.
        depth_view = replace(self.depth_view)
        BackgroundTask(
            self.root,
            lambda report: export_video(
                source, destination, stream.lower(), report, depth_view
            ),
            lambda percent=0: self.status.set(tr("Exporting video: {}%", percent)),
            finish, fail,
        )


def main():
    if sys.platform == "win32":
        try:
            # Draw sharply on screens that use scaling.
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    # By default, OpenCV keeps many threads busy between two small images.
    cv2.setNumThreads(2)
    root = tk.Tk()
    F200App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
