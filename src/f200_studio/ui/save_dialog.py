"""Dialog shown after taking a shot or recording: save it or discard it."""

import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from ..i18n import tr
from .theme import BORDER, PANEL, PANEL_HIGHLIGHT, TEXT


def name_error(name, folder, extension):
    """Return why a name cannot be used, or None."""
    if not name or set(name) & set('<>:"/\\|?*') or not name.isprintable():
        return tr('Enter a name without any of these: < > : " / \\ | ? *')
    if len(name) > 80:
        return tr("Enter a shorter name (up to 80 characters).")
    if (folder / (name + extension)).exists():
        return tr("That name is already in use. Enter another one.")
    return None


def can_write(folder):
    """Return whether files can be created in a folder."""
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


class SaveDialog(tk.Toplevel):
    """Ask for a name and a folder.

    ``path`` is the chosen file, or None if discarded.
    """

    def __init__(
        self, parent, title, name, folder, extension,
        details="", image=None, confirm_discard=None, px=round,
    ):
        super().__init__(parent, background=PANEL)
        self.withdraw()
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.folder = Path(folder)
        self.extension = extension
        self.confirm_discard = confirm_discard
        self.path = None

        body = ttk.Frame(self, padding=px(16))
        body.pack(fill=tk.BOTH, expand=True)
        if image is not None:
            image = image.copy()
            image.thumbnail((px(360), px(270)), Image.Resampling.LANCZOS)
            self.photo = ImageTk.PhotoImage(image)
            ttk.Label(body, image=self.photo).pack(pady=(0, px(12)))
        if details:
            ttk.Label(body, text=details).pack(anchor=tk.W, pady=(0, px(10)))
        ttk.Label(body, text=tr("Name:"), style="Muted.TLabel").pack(anchor=tk.W)
        self.name = tk.StringVar(value=name)
        self.entry = tk.Entry(
            body, textvariable=self.name, width=46, font=("Segoe UI", 10),
            background=PANEL_HIGHLIGHT, foreground=TEXT, insertbackground=TEXT,
            relief=tk.FLAT, highlightthickness=1, highlightbackground=BORDER,
        )
        self.entry.pack(fill=tk.X, ipady=px(5), pady=(px(4), px(12)))
        ttk.Label(body, text=tr("Folder:"), style="Muted.TLabel").pack(anchor=tk.W)
        place = ttk.Frame(body)
        place.pack(fill=tk.X, pady=(px(4), 0))
        ttk.Button(
            place, text=tr("Change..."), style="Option.TButton",
            command=self.choose_folder,
        ).pack(side=tk.RIGHT, anchor=tk.N, padx=(px(10), 0))
        self.folder_label = ttk.Label(place, text=self.folder, wraplength=px(290))
        self.folder_label.pack(side=tk.LEFT, anchor=tk.W)
        self.error = ttk.Label(body, foreground="#ff7b8d", wraplength=px(360))
        self.error.pack(anchor=tk.W, pady=(px(4), px(8)))
        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X)
        ttk.Button(
            buttons, text=tr("Save"), style="Accent.TButton", command=self.save
        ).pack(side=tk.RIGHT)
        ttk.Button(buttons, text=tr("Discard"), command=self.discard).pack(
            side=tk.RIGHT, padx=px(8)
        )

        self.bind("<Return>", lambda event: self.save())
        self.bind("<Escape>", lambda event: self.discard())
        self.protocol("WM_DELETE_WINDOW", self.discard)
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry("+{}+{}".format(max(0, x), max(0, y)))
        self.deiconify()
        self.lift()
        self.grab_set()
        self.entry.focus_force()
        self.entry.select_range(0, tk.END)

    def choose_folder(self):
        folder = filedialog.askdirectory(
            parent=self, title=tr("Select where to save it"),
            initialdir=str(self.folder), mustexist=True,
        )
        if folder:
            self.folder = Path(folder)
            self.folder_label.configure(text=self.folder)
            self.error.configure(text="")
        self.entry.focus_set()

    def save(self):
        name = self.name.get().strip()
        if name.lower().endswith(self.extension):
            name = name[: -len(self.extension)].rstrip()
        error = name_error(name, self.folder, self.extension)
        if not error and not can_write(self.folder):
            error = tr("Files cannot be saved in that folder. Select another one.")
        if error:
            self.error.configure(text=error)
            self.entry.focus_set()
            return
        self.path = self.folder / (name + self.extension)
        self.destroy()

    def discard(self):
        if self.confirm_discard and not messagebox.askyesno(
            self.title(), self.confirm_discard, default=messagebox.NO,
            icon=messagebox.WARNING, parent=self,
        ):
            return
        self.destroy()
