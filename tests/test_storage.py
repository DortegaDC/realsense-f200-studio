import json
import shutil
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from f200_studio import Frame, Sequence, convert_folder, export_video, import_folders
from f200_studio.recording import RecordingWriter


OLD = Path(__file__).resolve().parent / "data" / "v1"
OLD_SEQUENCE = OLD / "sequences" / "synthetic-motion"
OLD_SHOT = OLD / "shots" / "synthetic-motion-shot"


def make_writer(path, frames=3):
    writer = RecordingWriter(path, (48, 64), 30, 0.001)
    for index in range(frames):
        writer.write(
            np.full((48, 64, 3), 40 * index, np.uint8),
            np.full((48, 64), 50 * index, np.uint8),
            np.full((48, 64), 500 + index, np.uint16),
            elapsed_ms=index * 40.0,
        )
    return writer


def test_recording_is_one_zip_file_with_lossless_depth(tmp_path):
    path = tmp_path / "grabaci\u00f3n \u65e5\u672c.f200video"

    assert make_writer(path).close() == path
    assert list(tmp_path.iterdir()) == [path]
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert "rgb/00000000.jpg" in archive.namelist()
    with Sequence(path) as sequence:
        assert sequence.frame_count == 3
        assert sequence.timestamps_ms == {0: 0.0, 1: 40.0, 2: 80.0}
        frame = sequence.get_frame(2)
        assert np.all(frame.get_depth_data() == 502)
        assert frame.timestamp_ms == 80.0
        assert not frame.has_xyz


def test_empty_recording_leaves_nothing(tmp_path):
    assert make_writer(tmp_path / "a.f200video", frames=0).close() is None
    assert list(tmp_path.iterdir()) == []


def test_interrupted_recording_is_recovered(tmp_path):
    path = tmp_path / "a.f200video"
    writer = make_writer(path)
    writer.timestamps_file.close()
    (writer.work_dir / "depth" / "00000002.png").write_bytes(b"")

    assert convert_folder(writer.work_dir) == path
    with Sequence(path) as sequence:
        assert sequence.frame_count == 2
        assert sequence.metadata["complete"] is False
        assert len(list(sequence)) == 2


def test_failed_save_keeps_the_frames(tmp_path):
    path = tmp_path / "a.f200video"
    writer = make_writer(path)
    path.mkdir()

    with pytest.raises(OSError, match="frames are kept"):
        writer.close()
    assert (writer.work_dir / "rgb" / "00000002.jpg").is_file()


def test_old_recording_is_converted_without_losing_data(tmp_path):
    path = convert_folder(OLD_SEQUENCE, tmp_path / "new.f200video")

    with Sequence(OLD_SEQUENCE) as old, Sequence(path) as new:
        assert new.frame_count == old.frame_count
        assert new.timestamps_ms == old.timestamps_ms
        assert new.depth_intrinsics == old.depth_intrinsics
        for before, after in zip(old, new):
            assert np.array_equal(before.get_depth_data(), after.get_depth_data())
            assert cv2.PSNR(before.get_rgb(), after.get_rgb()) > 35
            assert cv2.PSNR(before.get_ir(), after.get_ir()) > 35


def test_old_shot_is_converted_exactly(tmp_path):
    folder = tmp_path / "shot"
    shutil.copytree(OLD_SHOT, folder)

    path = convert_folder(folder)

    assert path == tmp_path / "shot.f200shot"
    old, new = Frame(folder), Frame(path)
    for getter in (Frame.get_rgb, Frame.get_ir, Frame.get_xyz, Frame.get_depth_data):
        assert np.array_equal(getter(old), getter(new))
    with pytest.raises(FileExistsError):
        convert_folder(folder)


def test_old_recording_without_calibration_opens_and_converts(tmp_path):
    folder = tmp_path / "recording"
    shutil.copytree(OLD_SEQUENCE, folder)
    metadata_path = folder / "recording.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    del metadata["depth_intrinsics"]
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    for path in (folder, convert_folder(folder)):
        with Sequence(path) as sequence:
            assert sequence.depth_intrinsics is None
            assert not sequence.get_frame(0).has_xyz


def test_import_finds_everything_once_and_never_replaces(tmp_path):
    source = tmp_path / "old"
    shutil.copytree(OLD, source)
    broken = source / "broken"
    broken.mkdir()
    (broken / "recording.json").write_text("{}", encoding="utf-8")
    library = tmp_path / "library"
    library.mkdir()
    unrelated = library / "synthetic-motion.f200video"
    unrelated.write_bytes(b"another file")

    result = import_folders(source, library)

    assert sorted(path.name for path in result.imported) == [
        "synthetic-depth-shot.f200shot",
        "synthetic-depth.f200video",
        "synthetic-motion (2).f200video",
        "synthetic-motion-shot.f200shot",
    ]
    assert [folder for folder, _ in result.failed] == [broken]
    assert unrelated.read_bytes() == b"another file"

    again = import_folders(source, library)
    assert again.imported == []
    assert sorted(again.already_imported) == sorted(result.imported)


@pytest.mark.parametrize("stream", ["rgb", "ir", "depth"])
def test_exported_video_keeps_the_captured_speed(tmp_path, stream):
    source = tmp_path / "a.f200video"
    make_writer(source).close()

    video = export_video(source, tmp_path / "v\u00eddeo.avi", stream)

    capture = cv2.VideoCapture(str(video))
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 3
    assert capture.get(cv2.CAP_PROP_FPS) == pytest.approx(25)
    capture.release()
    with pytest.raises(ValueError, match="not available"):
        export_video(source, tmp_path / "xyz.avi", "xyz")
    assert sorted(p.suffix for p in tmp_path.iterdir()) == [".avi", ".f200video"]


def test_wrong_files_are_explained(tmp_path):
    recording = tmp_path / "a.f200video"
    make_writer(recording).close()
    with pytest.raises(ValueError, match="Open it with Sequence"):
        Frame(recording)

    damaged = tmp_path / "damaged.f200video"
    damaged.write_bytes(recording.read_bytes()[:500])
    with pytest.raises(ValueError, match="damaged"):
        Sequence(damaged)

    newer = tmp_path / "newer.f200video"
    with zipfile.ZipFile(newer, "w") as archive:
        archive.writestr("recording.json", json.dumps({"format_version": 3}))
    with pytest.raises(ValueError, match="newer version"):
        Sequence(newer)
