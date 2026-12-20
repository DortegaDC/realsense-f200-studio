"""Bars below the image: one for the camera and one for recordings."""

import tkinter as tk
from tkinter import ttk

from ..i18n import tr
from .widgets import Slider, Tooltip


def format_time(milliseconds):
    seconds = max(0, int(milliseconds / 1000))
    return "{:02d}:{:02d}".format(seconds // 60, seconds % 60)


def _add_shot_button(bar, on_shot):
    button = ttk.Button(bar, text=tr("Take shot"), command=on_shot)
    Tooltip([button], tr("Keep the image shown now and save it (S)"))
    return button


class LiveBar(ttk.Frame):
    """Record, take a shot, and see the speed or the recording time."""

    def __init__(self, master, px, on_record, on_shot):
        super().__init__(master, padding=(px(12), px(8)))
        self._record_button = ttk.Button(self, command=on_record)
        self._record_button.pack(side=tk.LEFT)
        Tooltip([self._record_button], tr("Record the camera to a file (R)"))
        _add_shot_button(self, on_shot).pack(side=tk.LEFT, padx=px(8))
        self._status = ttk.Label(self)
        self._status.pack(side=tk.RIGHT)

    def update_state(self, recording, enabled):
        self._record_button.configure(
            text=tr("\u25a0 Stop recording") if recording else tr("\u25cf Record"),
            style="Danger.TButton" if recording else "Accent.TButton",
            state=tk.NORMAL if enabled else tk.DISABLED,
        )
        self._status.configure(
            style="Recording.TLabel" if recording else "Muted.TLabel"
        )

    def set_status(self, text):
        self._status.configure(text=text)


class PlaybackBar(ttk.Frame):
    """Play, move through a recording, and take a shot of one frame."""

    def __init__(self, master, px, on_toggle, on_step, on_seek, on_end_seek, on_shot):
        super().__init__(master, padding=(px(12), px(8)))

        def add(text, help_text, command):
            button = ttk.Button(self, text=text, width=3, command=command)
            button.pack(side=tk.LEFT, padx=(0, px(4)))
            Tooltip([button], help_text)
            return button

        add("\u23ee", tr("Previous frame (left arrow)"), lambda: on_step(-1))
        self._play_button = add("", tr("Play or pause (space bar)"), on_toggle)
        add("\u23ed", tr("Next frame (right arrow)"), lambda: on_step(1))
        self._elapsed = ttk.Label(self)
        self._elapsed.pack(side=tk.LEFT, padx=(px(8), 0))
        _add_shot_button(self, on_shot).pack(side=tk.RIGHT, padx=(px(12), 0))
        self._total = ttk.Label(self, style="Muted.TLabel")
        self._total.pack(side=tk.RIGHT)
        self._timeline = Slider(self, px, on_seek, on_end_seek)
        self._timeline.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=px(8))

    def update_state(self, player):
        """Show the position of a ``Player`` and whether it is playing."""
        self._play_button.configure(
            text="\u25b6" if player.paused else "\u275a\u275a"
        )
        self._elapsed.configure(text=format_time(player.elapsed_ms))
        self._total.configure(
            text="{}    {} / {}".format(
                format_time(player.duration_ms),
                player.index + 1,
                player.last_index + 1,
            )
        )
        self._timeline.set_position(player.position)
