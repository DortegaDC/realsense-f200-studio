from pathlib import Path

import pytest

from f200_studio import driver


def test_local_copy_is_used_without_downloading(tmp_path, monkeypatch):
    setup = tmp_path / "setup.exe"
    setup.write_bytes(b"installer")
    monkeypatch.setattr(driver, "SETUP_SHA256", driver.hashlib.sha256(b"installer").hexdigest())
    monkeypatch.setattr(driver, "_download", lambda *args: pytest.fail("downloaded"))

    assert driver.prepare_installer(drivers_dir=tmp_path) == setup


def test_unexpected_download_is_rejected_and_explained(tmp_path, monkeypatch):
    wrong = tmp_path / "wrong.bin"
    wrong.write_bytes(b"not the driver")
    monkeypatch.setattr(driver, "DRIVER_URL", wrong.as_uri())
    target = tmp_path / "drivers"

    with pytest.raises(OSError, match="place it in this folder"):
        driver.prepare_installer(drivers_dir=target)
    assert list(target.iterdir()) == []


def test_camera_files_are_bundled():
    bundled = Path(driver.__file__).parent / "_camera"
    for name in ("realsense.dll", "rs.h", "pyrealsense/rsutilwrapper.cp311-win_amd64.pyd"):
        assert (bundled / name).is_file()
