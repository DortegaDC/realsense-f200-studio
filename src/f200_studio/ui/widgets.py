"""Small reusable widgets: explanations on hover and sliders."""

import tkinter as tk

from .theme import ACCENT, BORDER, DISABLED_TEXT, PANEL, PANEL_HIGHLIGHT, TEXT


class Tooltip:
    """Show an explanation when the pointer rests on any of some widgets.

    ``text`` can be a function, for explanations that depend on a value.
    """

    DELAY_MS = 450

    def __init__(self, widgets, text, wraplength=320):
        self.text = text
        self.wraplength = wraplength
        self.window = None
        self._after_id = None
        for widget in widgets:
            widget.bind("<Enter>", self._schedule, add="+")
            widget.bind("<Leave>", self.hide, add="+")
            widget.bind("<ButtonPress>", self.hide, add="+")
            widget.bind("<Destroy>", self.hide, add="+")

    def _schedule(self, event):
        self.hide()
        widget = event.widget
        self._widget = widget
        self._after_id = widget.after(self.DELAY_MS, lambda: self.show(widget))

    def show(self, widget):
        self._after_id = None
        self.window = window = tk.Toplevel(widget)
        window.wm_overrideredirect(True)
        window.attributes("-topmost", True)
        tk.Label(
            window, text=self.text() if callable(self.text) else self.text,
            justify=tk.LEFT, wraplength=self.wraplength, background=PANEL_HIGHLIGHT, foreground=TEXT,
            font=("Segoe UI", 9), padx=10, pady=8, highlightthickness=1,
            highlightbackground=ACCENT,
        ).pack()
        window.update_idletasks()
        x = widget.winfo_pointerx() + 16
        y = widget.winfo_pointery() + 18
        bottom = widget.winfo_screenheight() - 50
        if y + window.winfo_reqheight() > bottom:
            y = widget.winfo_pointery() - window.winfo_reqheight() - 10
        window.wm_geometry("+{}+{}".format(x, y))

    def hide(self, event=None):
        try:
            if self._after_id is not None:
                self._widget.after_cancel(self._after_id)
            if self.window is not None:
                self.window.destroy()
        except tk.TclError:
            pass  # The widget was destroyed with the window.
        self._after_id = None
        self.window = None


class Slider(tk.Canvas):
    """A bar with a handle that shows and changes a position from 0 to 1.

    ``on_move(position)`` is called while the user drags it, and ``on_release()``
    afterwards.
    """

    def __init__(self, master, px, on_move, on_release=lambda: None):
        super().__init__(
            master, height=px(22), background=PANEL, highlightthickness=0,
            borderwidth=0, cursor="hand2",
        )
        self.on_move = on_move
        self.on_release = on_release
        self.position = 0.0
        self.enabled = True
        self._margin = px(8)
        self._radius = px(6)
        self._track = self.create_line(0, 0, 0, 0, fill=BORDER, capstyle=tk.ROUND)
        self._done = self.create_line(0, 0, 0, 0, fill=ACCENT, capstyle=tk.ROUND)
        self._handle = self.create_oval(0, 0, 0, 0, fill=TEXT, outline="")
        self.itemconfigure(self._track, width=px(4))
        self.itemconfigure(self._done, width=px(4))
        self.bind("<Configure>", lambda event: self._draw())
        self.bind("<ButtonPress-1>", self._move)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._release)

    def set_position(self, position):
        self.position = min(1.0, max(0.0, position))
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "")
        self.itemconfigure(self._done, fill=ACCENT if enabled else BORDER)
        self.itemconfigure(self._handle, fill=TEXT if enabled else DISABLED_TEXT)

    def _draw(self):
        margin, radius = self._margin, self._radius
        middle = self.winfo_height() / 2
        end = max(margin, self.winfo_width() - margin)
        x = margin + (end - margin) * self.position
        self.coords(self._track, margin, middle, end, middle)
        self.coords(self._done, margin, middle, x, middle)
        self.coords(
            self._handle, x - radius, middle - radius, x + radius, middle + radius
        )

    def _move(self, event):
        if not self.enabled:
            return
        length = max(1, self.winfo_width() - 2 * self._margin)
        self.set_position((event.x - self._margin) / length)
        self.on_move(self.position)

    def _release(self, event):
        if self.enabled:
            self.on_release()
