"""Remember the language, files, folder, and layout between sessions."""

import json
from pathlib import Path

PREFERENCES_FILE = Path(__file__).resolve().parents[2] / "settings.json"
MAX_RECENT = 8


class Preferences:
    """Preferences are optional: a missing or damaged file uses the defaults."""

    def __init__(self, path=None):
        self.path = Path(path or PREFERENCES_FILE)
        self.language = "es"
        self.show_panel = True
        self.recent = []
        self.save_folder = ""  # Empty: the recordings folder of the app.
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        if data.get("language") in ("es", "en"):
            self.language = data["language"]
        self.show_panel = data.get("show_panel") is not False
        if isinstance(data.get("save_folder"), str):
            self.save_folder = data["save_folder"]
        recent = data.get("recent")
        if isinstance(recent, list):
            self.recent = [p for p in recent if isinstance(p, str)][:MAX_RECENT]

    def add_recent(self, path):
        path = str(Path(path).resolve())  # One entry per file.
        self.recent = [path, *(p for p in self.recent if p != path)][:MAX_RECENT]
        self.save()

    def save(self):
        data = {
            "language": self.language,
            "show_panel": self.show_panel,
            "recent": self.recent,
            "save_folder": self.save_folder,
        }
        try:
            self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass  # The app still works if its folder is read-only.
