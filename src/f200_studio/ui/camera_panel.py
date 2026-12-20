"""Left panel: start the camera and see or change its settings."""

import tkinter as tk
from tkinter import ttk

from ..camera_settings import CAMERA_SETTINGS, COLOR, DEPTH, SETTINGS_BY_KEY
from ..i18n import tr
from .theme import DISABLED_TEXT, PANEL, TEXT
from .widgets import Slider, Tooltip

# Wait until a slider stops moving before sending its value to the camera.
CHANGE_DELAY_MS = 180


class SwitchControl(ttk.Frame):
    """A check box for a setting that is on or off."""

    def __init__(self, master, px, label, on_change):
        super().__init__(master)
        self._variable = tk.BooleanVar()
        button = ttk.Checkbutton(
            self, text=label, variable=self._variable,
            command=lambda: on_change(float(self._variable.get())),
        )
        button.pack(anchor=tk.W, pady=px(4))
        self.hover_widgets = [button]

    def set(self, value):
        self._variable.set(bool(value))


class ValueControl(ttk.Frame):
    """Name, value, and slider of a setting with a range.

    After clicking the slider, the left and right arrows change it by one step.
    """

    def __init__(self, master, px, label, state, on_change):
        super().__init__(master)
        self._state = state  # SettingState
        self._on_change = on_change
        self._value = state.value
        self._name = ttk.Label(self, text=label)
        self._name.grid(row=0, column=0, sticky=tk.W)
        self._number = ttk.Label(self)
        self._number.grid(row=0, column=1, sticky=tk.E)
        self._slider = Slider(self, px, self._move)
        self._slider.grid(row=1, column=0, columnspan=2, sticky=tk.EW)
        self.columnconfigure(0, weight=1)
        self.hover_widgets = [self._name, self._number, self._slider]

        self._slider.bind(
            "<ButtonPress-1>", lambda event: self._slider.focus_set(), add="+"
        )
        self._slider.bind("<Left>", lambda event: self._change(self._value - self._step))
        self._slider.bind("<Right>", lambda event: self._change(self._value + self._step))

    @property
    def _step(self):
        return self._state.step if self._state.step > 0 else 1

    def set(self, value):
        """Show a value without reporting a change."""
        self._value = value
        self._number.configure(text="{:g}".format(value))
        self._slider.set_position(
            (value - self._state.minimum) / (self._state.maximum - self._state.minimum)
        )

    def set_enabled(self, enabled):
        self._slider.set_enabled(enabled)
        color = TEXT if enabled else DISABLED_TEXT
        self._name.configure(foreground=color)
        self._number.configure(foreground=color)

    def _move(self, position):
        state = self._state
        steps = position * (state.maximum - state.minimum) / self._step
        self._change(state.minimum + round(steps) * self._step)

    def _change(self, value):
        if not self._slider.enabled:
            return
        value = min(self._state.maximum, max(self._state.minimum, value))
        changed = value != self._value
        self.set(value)  # Also moves the handle to the nearest valid value.
        if changed:
            self._on_change(value)


class CameraPanel(ttk.Frame):
    """The panel has three contents: live controls, file values, or a hint.

    ``on_toggle()`` starts or stops the camera, ``on_change(key, value)`` changes
    a setting, and ``on_restore()`` restores the default values.
    """

    def __init__(self, master, px, on_toggle, on_change, on_restore):
        super().__init__(master, width=px(270))
        self.pack_propagate(False)
        self._px = px
        self._on_change = on_change
        self._on_restore = on_restore
        self._controls = {}  # Live control of each setting by key.
        self._settings = {}  # SettingState by key while the camera is on.
        self._pending = {}  # Scheduled changes by key.
        self._color_open = False
        self._update_color_section = None  # Function, while the section exists.

        top = ttk.Frame(self, padding=(px(12), px(12), px(12), px(6)))
        top.pack(fill=tk.X)
        self._toggle_button = ttk.Button(top, command=on_toggle)
        self._toggle_button.pack(fill=tk.X)
        self._camera_status = ttk.Label(
            top, style="Muted.TLabel", wraplength=px(240)
        )
        self._camera_status.pack(anchor=tk.W, pady=(px(8), 0))
        self._create_scroll_area()

    # ----- Contents -----

    def show_live(self, camera):
        """Show the controls of a connected ``LiveCamera``."""
        self._clear()
        self._toggle_button.configure(text=tr("Stop camera"), style="TButton")
        self._camera_status.configure(text=tr("\u25cf Connected: {}", camera.name))
        self._settings = camera.settings
        for rows, key in self._add_sections(camera.settings):
            self._add_control(rows, key)
        ttk.Button(
            self._rows, text=tr("Restore default settings"), command=self._on_restore
        ).pack(fill=tk.X, pady=(self._px(14), 0))
        self._update_automatic()

    def show_file(self, values):
        """Show the settings saved in a file; they cannot be changed."""
        self._show_camera_off()
        self._add_message(
            tr("Settings used for this file:")
            if any(key in SETTINGS_BY_KEY for key in values)
            else tr("This file does not include camera settings.")
        )
        for rows, key in self._add_sections(values):
            self._add_value(rows, key, values[key])

    def show_hint(self):
        self._show_camera_off()
        self._add_message(tr("Start the camera to see and change its settings."))

    def open_color_section(self):
        """Show the settings of the color image, which start closed."""
        self._color_open = True
        if self._update_color_section is not None:
            self._update_color_section()

    def _show_camera_off(self):
        self._clear()
        self._toggle_button.configure(text=tr("Start camera"), style="Accent.TButton")
        self._camera_status.configure(text=tr("The camera is off."))

    def _clear(self):
        self.cancel_changes()
        for child in self._rows.winfo_children():
            child.destroy()
        self._controls = {}
        self._settings = {}
        self._update_color_section = None

    def _add_message(self, text):
        ttk.Label(
            self._rows, text=text, style="Muted.TLabel", wraplength=self._px(240)
        ).pack(anchor=tk.W, pady=self._px(6))

    def _add_sections(self, values):
        """Add the depth and color sections and yield (rows, key) to fill them."""
        for group in (DEPTH, COLOR):
            keys = [s.key for s in CAMERA_SETTINGS if s.group == group]
            keys = [key for key in keys if key in values]
            if keys:
                rows = self._add_section(group)
                for key in keys:
                    yield rows, key

    def _add_section(self, group):
        """Add a heading. The color section can be opened and closed."""
        rows = ttk.Frame(self._rows)
        if group == DEPTH:
            heading = ttk.Label(
                self._rows, text=tr(group).upper(), style="Heading.TLabel"
            )
            heading.pack(anchor=tk.W, pady=(self._px(8), 0))
            rows.pack(fill=tk.X)
            return rows

        heading = ttk.Button(self._rows, style="Link.TButton")
        heading.pack(anchor=tk.W, pady=(self._px(12), 0))

        def update():
            arrow = "\u25be" if self._color_open else "\u25b8"
            heading.configure(text="{}  {}".format(arrow, tr(group).upper()))
            if self._color_open:
                rows.pack(fill=tk.X, after=heading)
            else:
                rows.pack_forget()

        def toggle():
            self._color_open = not self._color_open
            update()

        heading.configure(command=toggle)
        self._update_color_section = update
        update()
        return rows

    # ----- One setting -----

    def _help(self, key):
        """Explain a setting, and its range when the camera is on."""
        setting = SETTINGS_BY_KEY[key]
        text = "{}\n\n{}".format(tr(setting.label), tr(setting.help))
        state = self._settings.get(key)
        if state is None or setting.switch:
            return text
        limits = (state.minimum, state.maximum, state.default)
        return text + "\n\n" + tr(
            "From {} to {}. Default: {}.", *("{:g}".format(v) for v in limits)
        )

    def _add_value(self, rows, key, value):
        row = ttk.Frame(rows)
        row.pack(fill=tk.X, pady=self._px(3))
        name = ttk.Label(row, text=tr(SETTINGS_BY_KEY[key].label), style="Muted.TLabel")
        name.pack(side=tk.LEFT)
        if SETTINGS_BY_KEY[key].switch:
            text = tr("Yes") if value else tr("No")
        else:
            text = "{:g}".format(value) if isinstance(value, (int, float)) else value
        shown = ttk.Label(row, text=text)
        shown.pack(side=tk.RIGHT)
        Tooltip([name, shown], self._help(key), self._px(320))

    def _add_control(self, rows, key):
        """Add a check box for a switch, or a slider for a value."""
        label = tr(SETTINGS_BY_KEY[key].label)
        state = self._settings[key]
        if SETTINGS_BY_KEY[key].switch:
            control = SwitchControl(
                rows, self._px, label, lambda value: self._schedule_change(key, value)
            )
        else:
            control = ValueControl(
                rows, self._px, label, state,
                lambda value: self._schedule_change(key, value),
            )
        control.set(state.value)
        control.pack(fill=tk.X, pady=(self._px(8), 0))
        self._controls[key] = control
        Tooltip(control.hover_widgets, lambda: self._help(key), self._px(320))

    # ----- Changes -----

    def _schedule_change(self, key, value):
        if key in self._pending:
            self.after_cancel(self._pending[key])

        def change():
            del self._pending[key]
            if value != self._settings[key].value:
                self._on_change(key, value)

        self._pending[key] = self.after(CHANGE_DELAY_MS, change)

    def cancel_changes(self):
        """Forget the changes that were not sent to the camera yet."""
        for callback_id in self._pending.values():
            self.after_cancel(callback_id)
        self._pending.clear()

    def refresh(self):
        """Move the controls to the values that the camera is using."""
        for key, control in self._controls.items():
            if key not in self._pending:  # Otherwise, the user is moving it.
                control.set(self._settings[key].value)
        self._update_automatic()

    def _update_automatic(self):
        """Disable the values that the camera controls by itself."""
        for key, control in self._controls.items():
            automatic = self._settings.get(SETTINGS_BY_KEY[key].automatic)
            if automatic is not None:
                control.set_enabled(not automatic.value)

    # ----- Scrolling -----

    def _create_scroll_area(self):
        self._canvas = canvas = tk.Canvas(
            self, background=PANEL, highlightthickness=0, borderwidth=0, width=1
        )
        self._scrollbar = ttk.Scrollbar(
            self, orient=tk.VERTICAL, command=canvas.yview
        )
        canvas.configure(yscrollcommand=self._scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        padding = (self._px(12), 0, self._px(12), self._px(12))
        self._rows = ttk.Frame(canvas, padding=padding)
        self._window = canvas.create_window(0, 0, window=self._rows, anchor=tk.NW)
        self._rows.bind("<Configure>", self._resize)
        canvas.bind("<Configure>", self._resize)

    def _resize(self, event=None):
        canvas = self._canvas
        canvas.itemconfigure(self._window, width=canvas.winfo_width())
        canvas.configure(scrollregion=canvas.bbox(tk.ALL))
        # Show the scroll bar only when it is needed.
        shown = bool(self._scrollbar.winfo_manager())
        needed = self._rows.winfo_reqheight() > canvas.winfo_height() > 1
        if needed and not shown:
            self._scrollbar.pack(side=tk.RIGHT, fill=tk.Y, before=canvas)
        elif shown and not needed:
            self._scrollbar.pack_forget()
            canvas.yview_moveto(0)

    def on_mouse_wheel(self, event):
        """Scroll when the pointer is over the panel."""
        x = event.x_root - self.winfo_rootx()
        y = event.y_root - self.winfo_rooty()
        if (
            self._scrollbar.winfo_ismapped()
            and 0 <= x < self.winfo_width()
            and 0 <= y < self.winfo_height()
        ):
            self._canvas.yview_scroll(-2 if event.delta > 0 else 2, "units")
            return "break"
        return None
