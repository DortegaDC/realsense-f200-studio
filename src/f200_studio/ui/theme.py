"""Colors, styles, and screen scaling shared by the interface."""

import tkinter as tk
from tkinter import ttk

BACKGROUND = "#101318"
PANEL = "#191e26"
PANEL_HIGHLIGHT = "#242b35"
BORDER = "#303946"
TEXT = "#e6edf3"
MUTED_TEXT = "#98a5b3"
DISABLED_TEXT = "#687381"
ACCENT = "#19b8a6"
ACCENT_DARK = "#147f77"
ACCENT_HOVER = "#25c7b5"
DANGER = "#a8384b"
DANGER_HOVER = "#c34a5d"


def create_menu(parent):
    """Return an empty menu with the application colors."""
    return tk.Menu(
        parent, tearoff=False, borderwidth=0, font=("Segoe UI", 9),
        background=PANEL_HIGHLIGHT, foreground=TEXT, selectcolor=TEXT,
        activebackground=ACCENT_DARK, activeforeground="#ffffff",
        disabledforeground=DISABLED_TEXT,
    )


class Theme:
    """Apply the dark style and convert sizes to the scaling of the screen."""

    def __init__(self, root):
        self.root = root
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self._configure()

    def px(self, value):
        """Convert a size designed at 100% scaling to this screen."""
        return round(value * self.scale)

    def _configure(self):
        """Style every ttk widget used by the application."""
        self.root.configure(background=BACKGROUND)
        style = ttk.Style(self.root)
        style.theme_use("clam")
        px = self.px
        semibold = ("Segoe UI Semibold", 9)
        style.configure(".", background=PANEL, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("TFrame", background=PANEL)
        style.configure("Back.TFrame", background=BACKGROUND)
        style.configure("TLabel", background=PANEL, foreground=TEXT)
        style.configure("Muted.TLabel", foreground=MUTED_TEXT)
        style.configure("Heading.TLabel", foreground=MUTED_TEXT, font=semibold)
        style.configure(
            "Recording.TLabel", foreground="#ff7b8d", font=("Segoe UI Semibold", 10)
        )
        style.configure(
            "TButton", background=PANEL_HIGHLIGHT, foreground=TEXT, borderwidth=0,
            padding=(px(13), px(7)), font=semibold,
        )
        style.map(
            "TButton",
            background=[("disabled", PANEL), ("pressed", ACCENT), ("active", BORDER)],
            foreground=[("disabled", DISABLED_TEXT), ("pressed", BACKGROUND)],
        )
        style.configure(
            "TMenubutton", background=PANEL_HIGHLIGHT, foreground=TEXT,
            borderwidth=0, padding=(px(13), px(7)), font=semibold, arrowcolor=TEXT,
            arrowsize=px(4),
        )
        style.map("TMenubutton", background=[("active", BORDER)])
        for name, color, hover in (
            ("Accent.TButton", ACCENT_DARK, ACCENT_HOVER),
            ("Danger.TButton", DANGER, DANGER_HOVER),
        ):
            style.configure(name, background=color, foreground="#ffffff")
            style.map(
                name,
                background=[("disabled", PANEL), ("pressed", color), ("active", hover)],
            )
        style.configure(
            "Link.TButton", background=PANEL, foreground=MUTED_TEXT,
            padding=(0, px(4)),
        )
        style.configure(
            "Tab.TRadiobutton", background=BACKGROUND, foreground=MUTED_TEXT,
            padding=(px(14), px(7)), font=semibold,
        )
        style.layout(
            "Tab.TRadiobutton",
            [(
                "Radiobutton.padding",
                {
                    "sticky": "nswe",
                    "children": [("Radiobutton.label", {"sticky": "nswe"})],
                },
            )],
        )
        style.map(
            "Tab.TRadiobutton",
            background=[("selected", ACCENT_DARK), ("active", PANEL_HIGHLIGHT)],
            foreground=[("selected", "#ffffff"), ("active", TEXT)],
        )
        # The same buttons, smaller and over a panel.
        style.configure(
            "Option.TRadiobutton", background=PANEL, foreground=MUTED_TEXT,
            padding=(px(9), px(4)), font=semibold,
        )
        style.layout("Option.TRadiobutton", style.layout("Tab.TRadiobutton"))
        style.map(
            "Option.TRadiobutton",
            background=[
                ("disabled", PANEL), ("selected", ACCENT_DARK),
                ("active", PANEL_HIGHLIGHT),
            ],
            foreground=[
                ("disabled", DISABLED_TEXT), ("selected", "#ffffff"), ("active", TEXT),
            ],
        )
        style.configure("Option.TButton", padding=(px(9), px(4)))
        style.configure(
            "TCheckbutton", indicatorsize=px(14), indicatormargin=(0, 0, px(8), 0),
            indicatorbackground=PANEL_HIGHLIGHT,
            indicatorforeground=TEXT,
        )
        style.map(
            "TCheckbutton",
            background=[("active", PANEL)],
            foreground=[("disabled", DISABLED_TEXT)],
            indicatorbackground=[("selected", ACCENT_DARK)],
        )
        style.configure(
            "Vertical.TScrollbar", background=PANEL_HIGHLIGHT, troughcolor=PANEL,
            bordercolor=PANEL, lightcolor=PANEL_HIGHLIGHT, darkcolor=PANEL_HIGHLIGHT,
            arrowcolor=MUTED_TEXT,
        )
        style.map("Vertical.TScrollbar", background=[("active", BORDER)])
