"""A small box with a number that is typed, or changed by dragging over it."""

import math
import tkinter as tk
from tkinter import ttk

from ..i18n import tr
from .theme import ACCENT, ACCENT_DARK, BORDER, PANEL_HIGHLIGHT, TEXT
from .widgets import Tooltip

SHIFT = 0x1  # Bit of ``event.state``


def parse_number(text, unit):
    """Return the number in a text such as ``12,5 mm``, or None."""
    text = text.strip().lower()
    if text.endswith(unit):
        text = text[: -len(unit)]
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


class NumberField(ttk.Frame):
    """Name and box of a number, by default in millimeters.

    Dragging up or down over it changes the value, and a click lets the user type the
    exact one. The wheel and the up and down arrows change it by 1. With Shift, every
    movement is 10 times larger. ``on_change(value)`` is called after each change.
    """

    def __init__(
        self, master, px, label, limits, on_change, explanation, per_pixel=1.0,
        unit=" mm",
    ):
        super().__init__(master)
        self.value = limits[0]
        self._limits = limits
        self._on_change = on_change
        self._per_pixel = per_pixel
        self._unit = unit
        self._drag_threshold = px(3)
        self._drag_y = None  # Last pointer position while the button is pressed.
        self._drag_value = 0.0  # Not rounded, so that slow movements add up.
        self._dragging = False
        self._typing = False

        name = ttk.Label(self, text=label, style="Muted.TLabel")
        name.pack(side=tk.LEFT, padx=(0, px(5)))
        self.entry = entry = tk.Entry(
            self, width=9, justify=tk.CENTER, relief=tk.FLAT, font=("Segoe UI", 9),
            background=PANEL_HIGHLIGHT, foreground=TEXT, insertbackground=TEXT,
            selectbackground=ACCENT_DARK, selectforeground="#ffffff",
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
        )
        entry.pack(side=tk.LEFT, ipady=px(2))
        # Before the other actions, because some of them stop the event.
        Tooltip(
            [name, entry],
            "{}\n\n{}".format(
                explanation,
                tr(
                    "Drag up or down to change it, or click and type the exact value. "
                    "With Shift it changes faster."
                ),
            ),
            px(320),
        )
        for widget in (name, entry):
            widget.configure(cursor="sb_v_double_arrow")
            widget.bind("<ButtonPress-1>", self._press, add="+")
            widget.bind("<B1-Motion>", self._drag)
            widget.bind("<ButtonRelease-1>", self._release)
            widget.bind("<MouseWheel>", self._turn_wheel)
        entry.bind("<FocusIn>", self._start_typing)
        entry.bind("<FocusOut>", self._stop_typing)
        entry.bind("<Return>", self._leave)
        entry.bind("<KP_Enter>", self._leave)
        entry.bind("<Escape>", self._cancel)
        entry.bind("<Up>", lambda event: self._step(1, event))
        entry.bind("<Down>", lambda event: self._step(-1, event))
        self._show()

    def set(self, value):
        """Show a value without calling ``on_change``."""
        self.value = value
        self._show()

    def _show(self):
        self._text = "{:g}{}".format(self.value, self._unit)
        self.entry.delete(0, tk.END)
        self.entry.insert(0, self._text)

    def _change(self, value):
        low, high = self._limits
        value = min(high, max(low, value))
        changed = value != self.value
        self.set(value)
        if changed:
            self._on_change(value)

    # ----- Dragging -----

    def _press(self, event):
        if self._typing and event.widget is self.entry:
            return None  # The box moves the cursor and selects text as usual.
        self._leave()
        self._drag_y = event.y
        self._drag_value = self.value
        self._dragging = False
        return "break"

    def _drag(self, event):
        if self._drag_y is None:
            return None
        pixels = self._drag_y - event.y
        if not self._dragging and abs(pixels) < self._drag_threshold:
            return "break"
        self._dragging = True
        self._drag_y = event.y
        low, high = self._limits
        change = pixels * self._per_pixel * self._multiplier(event)
        self._drag_value = min(high, max(low, self._drag_value + change))
        self._change(round(self._drag_value))
        return "break"

    def _release(self, event):
        if self._drag_y is None:
            return None
        self._drag_y = None
        if not self._dragging:
            self.entry.focus_set()
        return "break"

    # ----- Wheel and arrows -----

    @staticmethod
    def _multiplier(event):
        return 10 if event.state & SHIFT else 1

    def _turn_wheel(self, event):
        return self._step(1 if event.delta > 0 else -1, event)

    def _step(self, direction, event):
        self._accept()
        self._change(self.value + direction * self._multiplier(event))
        if self._typing:
            self.entry.select_range(0, tk.END)
        return "break"  # The wheel and the arrows have other uses in the window.

    # ----- Typing -----

    def _start_typing(self, event):
        self._typing = True
        self.entry.configure(cursor="xterm")
        self.entry.select_range(0, tk.END)
        self.entry.icursor(tk.END)

    def _stop_typing(self, event):
        self._accept()
        self._typing = False
        self.entry.configure(cursor="sb_v_double_arrow")
        self.entry.select_clear()

    def _accept(self):
        """Use the typed number, or return to the last one if it is not valid."""
        text = self.entry.get()
        if text == self._text:
            return
        value = parse_number(text, self._unit.strip())
        self._change(self.value if value is None else value)

    def _cancel(self, event):
        self._show()
        return self._leave()

    def _leave(self, event=None):
        """Return the keyboard to the window, which accepts what was typed."""
        self._accept()
        self.winfo_toplevel().focus_set()
        return "break"
