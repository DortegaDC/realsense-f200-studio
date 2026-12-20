"""The menus at the top of the window."""

import tkinter as tk
from pathlib import Path

from ..i18n import tr
from .image_view import IMAGE_TYPES, image_type_label
from .theme import ACCENT_DARK, DISABLED_TEXT, PANEL, PANEL_HIGHLIGHT, TEXT


class MenuBar(tk.Frame):
    """Menus for the commands of ``app`` (an ``F200App``).

    The state of each command is updated just before its menu opens.
    """

    def __init__(self, master, app):
        super().__init__(master, background=PANEL)
        self.app = app
        self._build_file_menu()
        self._build_view_menu()
        self._build_camera_menu()
        self._build_help_menu()

    def _create_menu(self, parent):
        return tk.Menu(
            parent, tearoff=False, borderwidth=0, font=("Segoe UI", 9),
            background=PANEL_HIGHLIGHT, foreground=TEXT, selectcolor=TEXT,
            activebackground=ACCENT_DARK, activeforeground="#ffffff",
            disabledforeground=DISABLED_TEXT,
        )

    def _add_menu(self, title, before_open=None):
        button = tk.Menubutton(
            self, text=title, underline=0, background=PANEL, foreground=TEXT,
            activebackground=PANEL_HIGHLIGHT, activeforeground=TEXT,
            font=("Segoe UI", 9), padx=self.app.px(10), pady=self.app.px(6),
            borderwidth=0, highlightthickness=0,
        )
        button.pack(side=tk.LEFT)
        menu = self._create_menu(button)
        if before_open is not None:
            menu.configure(postcommand=before_open)
        button.configure(menu=menu)
        return menu

    @staticmethod
    def _add_command(menu, label, command, key=""):
        """Add a command and return its position in the menu."""
        menu.add_command(label=label, accelerator=key, command=command)
        return menu.index(tk.END)

    @staticmethod
    def _enable(menu, item, enabled):
        menu.entryconfigure(item, state=tk.NORMAL if enabled else tk.DISABLED)

    # ----- File -----

    def _build_file_menu(self):
        app = self.app
        self._file = menu = self._add_menu(tr("File"), self._update_file_menu)
        self._add_command(menu, tr("Open..."), app.open_dialog, "Ctrl+O")
        self._recent = self._create_menu(menu)
        menu.add_cascade(label=tr("Open recent"), menu=self._recent)
        menu.add_separator()
        self._shot_item = self._add_command(menu, tr("Take shot"), app.take_shot, "S")
        self._export_item = self._add_command(
            menu, tr("Export video (AVI)..."), app.export_recording, "Ctrl+E"
        )
        menu.add_separator()
        self._import_item = self._add_command(
            menu, tr("Import version 1.0 folders..."), app.import_old_folders
        )
        self._add_command(menu, tr("Show my files"), app.show_files)
        menu.add_separator()
        self._add_command(menu, tr("Exit"), app.close)

    def _update_file_menu(self):
        app = self.app
        self._enable(self._file, self._shot_item, app.can_take_shot)
        self._enable(self._file, self._export_item, app.can_export)
        self._enable(self._file, self._import_item, app.can_import)

        self._recent.delete(0, tk.END)
        recent = [path for path in app.preferences.recent if Path(path).exists()]
        for path in recent:
            self._recent.add_command(
                label=Path(path).name, command=lambda path=path: app.open_path(path)
            )
        if not recent:
            self._recent.add_command(label=tr("(None)"), state=tk.DISABLED)

    # ----- View -----

    def _build_view_menu(self):
        app = self.app
        menu = self._add_menu(tr("View"))
        for number, key in enumerate(IMAGE_TYPES, 1):
            menu.add_radiobutton(
                label=image_type_label(key), value=key, variable=app.image_type,
                accelerator=str(number), command=app.show_selected_image,
            )
        menu.add_separator()
        self._add_command(menu, tr("Fit image to window"), app.fit_image, "F")
        menu.add_checkbutton(
            label=tr("Camera panel"), accelerator="P", variable=app.panel_visible,
            command=app.update_panel_visibility,
        )
        menu.add_separator()
        languages = self._create_menu(menu)
        menu.add_cascade(label=tr("Language"), menu=languages)
        for code, name in (("es", "Espa\u00f1ol"), ("en", "English")):
            languages.add_radiobutton(
                label=name, value=code, variable=app.language,
                command=app.change_language,
            )

    # ----- Camera -----

    def _build_camera_menu(self):
        app = self.app
        self._camera = menu = self._add_menu(tr("Camera"), self._update_camera_menu)
        self._start_item = self._add_command(menu, "", app.toggle_camera)
        self._record_item = self._add_command(menu, "", app.toggle_recording, "R")
        menu.add_separator()
        self._restore_item = self._add_command(
            menu, tr("Restore default settings"), app.restore_settings
        )
        self._driver_item = self._add_command(
            menu, tr("Install camera driver..."), app.install_driver
        )

    def _update_camera_menu(self):
        app = self.app
        self._camera.entryconfigure(
            self._start_item,
            label=tr("Stop camera") if app.camera else tr("Start camera"),
        )
        self._camera.entryconfigure(
            self._record_item,
            label=tr("Stop recording") if app.recording else tr("Record"),
        )
        self._enable(self._camera, self._record_item, app.can_record)
        self._enable(self._camera, self._restore_item, app.camera is not None)
        self._enable(self._camera, self._driver_item, not app.preparing_driver)

    # ----- Help -----

    def _build_help_menu(self):
        menu = self._add_menu(tr("Help"))
        self._add_command(
            menu, tr("Keyboard shortcuts"), self.app.show_shortcuts, "F1"
        )
        self._add_command(menu, tr("About F200 Studio"), self.app.show_about)
