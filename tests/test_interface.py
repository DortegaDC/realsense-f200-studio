import ast
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from f200_studio import Frame, Sequence, __version__, i18n, open_file
from f200_studio.camera_settings import CAMERA_SETTINGS
from f200_studio.preferences import Preferences
from f200_studio.recording import RecordingWriter
from f200_studio.ui.number_field import NumberField, parse_number
from f200_studio.ui.save_dialog import can_write, name_error


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "data"


@pytest.fixture(autouse=True)
def restore_language():
    yield
    i18n.set_language("es")


def interface_texts():
    source_dir = ROOT / "src/f200_studio"
    for path in (*source_dir.glob("*.py"), *source_dir.glob("ui/*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                if isinstance(node.args[0], ast.Constant):
                    yield node.args[0].value
    for setting in CAMERA_SETTINGS:
        yield from (setting.group, setting.label, setting.help)


def test_every_interface_text_has_a_spanish_translation():
    texts = set(interface_texts())
    assert texts == set(i18n.SPANISH)
    for text in texts:
        assert text.count("{}") == i18n.SPANISH[text].count("{}"), text


def test_language_can_be_changed():
    assert i18n.tr("Key {}", 3) == "Tecla 3"
    assert "dañado" in i18n.tr_error(
        ValueError("a.f200shot is damaged or is not an F200 Studio file.")
    )
    i18n.set_language("en")
    assert i18n.tr("Key {}", 3) == "Key 3"


def test_open_file_recognizes_the_content(tmp_path):
    assert isinstance(open_file(DATA / "synthetic-motion.f200shot"), Frame)
    with open_file(DATA / "synthetic-motion.f200video") as recording:
        assert isinstance(recording, Sequence)

    other = tmp_path / "other.f200video"
    other.write_bytes(b"not a ZIP file")
    with pytest.raises(ValueError, match="not an F200 Studio file"):
        open_file(other)


def test_recording_is_named_or_discarded_after_it_stops(tmp_path):
    image = np.zeros((4, 4), np.uint8)
    frame = (np.dstack([image] * 3), image, image.astype(np.uint16))

    recording = RecordingWriter(tmp_path / "a.f200video", (4, 4), 30, 0.001)
    recording.write(*frame)
    named = recording.close(output_path=tmp_path / "named.f200video")
    with open_file(named) as saved:
        assert saved.metadata["software"] == "F200 Studio " + __version__
    assert [path.name for path in tmp_path.iterdir()] == ["named.f200video"]

    recording = RecordingWriter(tmp_path / "b.f200video", (4, 4), 30, 0.001)
    recording.write(*frame)
    recording.discard()
    assert [path.name for path in tmp_path.iterdir()] == ["named.f200video"]

    assert name_error("named", tmp_path, ".f200video")
    assert name_error("a/b", tmp_path, ".f200video")
    assert name_error("", tmp_path, ".f200video")
    assert name_error("other", tmp_path, ".f200video") is None


def test_preferences_survive_restart_and_damage(tmp_path):
    path = tmp_path / "settings.json"
    preferences = Preferences(path)
    assert preferences.language == "es"
    preferences.language = "en"
    preferences.save_folder = "D:/Scans"
    for number in range(10):
        preferences.add_recent(tmp_path / str(number))
    preferences.add_recent(tmp_path / "other" / ".." / "5")

    loaded = Preferences(path)
    assert loaded.language == "en" and loaded.save_folder == "D:/Scans"
    names = [Path(recent).name for recent in loaded.recent]
    assert names == ["5", "9", "8", "7", "6", "4", "3", "2"]

    path.write_text("[damaged", encoding="utf-8")
    assert Preferences(path).recent == []


def test_the_last_folder_is_used_again(tmp_path, monkeypatch):
    from f200_studio import gui

    own, other = tmp_path / "app" / "recordings", tmp_path / "other"
    other.mkdir()
    monkeypatch.setattr(gui, "RECORDINGS_DIR", own)
    app = gui.F200App.__new__(gui.F200App)  # The window is not needed.
    app.preferences = Preferences(tmp_path / "settings.json")
    assert app.save_folder == own and can_write(own)

    app._remember_folder(other)
    assert app.save_folder == other
    other.rmdir()  # For example, a USB drive that was removed.
    assert app.save_folder == own and not can_write(other)
    app._remember_folder(own)
    assert app.preferences.save_folder == ""


def create_window(tk):
    """Return a hidden window, or skip the test if there is no screen.

    Windows sometimes fails to create the second window of a process, so it retries.
    """
    for attempt in range(5):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            error = exc
            time.sleep(0.1)
        else:
            root.withdraw()
            return root
    pytest.skip("No screen is available: {}".format(error))


def test_typed_distances():
    assert parse_number("500 mm", "mm") == parse_number(" 500MM", "mm") == 500
    assert parse_number("12,5", "mm") == parse_number("12.5mm", "mm") == 12.5
    assert parse_number("-30\u00b0", "\u00b0") == parse_number("-30", "\u00b0") == -30
    for text in ("", "mm", "near", "nan", "inf"):
        assert parse_number(text, "mm") is None


def test_number_field_is_dragged_or_typed():
    tk = pytest.importorskip("tkinter")
    root = create_window(tk)
    changes = []
    try:
        field = NumberField(
            root, round, "Distance", (50, 2000), changes.append, "Help"
        )
        field.pack()
        field.entry.winfo_id()  # Creates the box, to receive events.
        field.set(500)
        assert field.entry.get() == "500 mm" and not changes

        def drag(*positions, state=0):
            """Press at 0 and move; the coordinates grow downwards."""
            field.entry.event_generate("<ButtonPress-1>", y=0)
            for y in positions:
                field.entry.event_generate("<B1-Motion>", y=y, state=state | 0x100)
            field.entry.event_generate("<ButtonRelease-1>", y=0)

        drag(-10, -30)
        assert field.value == 530 and changes == [510, 530]
        drag(5, state=1)
        assert field.value == 480
        drag(5000, 4990)  # It stops at the limit and returns immediately.
        assert field.value == 60

        def enter(text):
            field.entry.delete(0, tk.END)
            field.entry.insert(0, text)
            field._leave()

        del changes[:]
        enter("432,5")
        assert field.entry.get() == "432.5 mm" and changes == [432.5]
        enter("wrong")
        enter("432.5")
        assert field.entry.get() == "432.5 mm" and changes == [432.5]
        enter("9999")
        assert field.value == 2000
    finally:
        root.destroy()


def test_files_can_be_used_without_driver_or_camera(tmp_path, monkeypatch):
    """Open the real window and fail if it uses anything from the camera."""
    tk = pytest.importorskip("tkinter")
    from f200_studio import gui

    def unexpected(*args, **kwargs):
        raise AssertionError("The camera or an error message was used.")

    monkeypatch.setattr(gui, "LiveCamera", unexpected)
    monkeypatch.setattr(gui, "is_driver_installed", lambda: False)
    monkeypatch.setattr(gui.messagebox, "showerror", unexpected)
    questions = []
    monkeypatch.setattr(
        gui.messagebox, "askyesno", lambda *args, **options: questions.append(args)
    )
    root = create_window(tk)
    app = gui.F200App(root, Preferences(tmp_path / "settings.json"))
    try:
        app.open_path(DATA / "synthetic-motion.f200video")
        assert app.mode is gui.Mode.PLAYBACK
        app.step_playback(1)
        for key in gui.IMAGE_TYPES:
            app.select_image(key)
            assert app.view.image is not None, key
        app.open_path(DATA / "synthetic-motion.f200shot")
        assert app.mode is gui.Mode.SHOT and app.can_take_shot

        # Only starting the camera asks about the driver.
        assert not questions
        app.toggle_recording()
        assert len(questions) == 1 and app.mode is gui.Mode.SHOT
        assert "pyrealsense" not in sys.modules
    finally:
        app.close()
