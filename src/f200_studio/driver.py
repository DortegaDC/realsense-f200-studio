"""Find, download, and start the official Intel F200 driver installer.

Intel's license does not allow this project to redistribute the driver, so it is
downloaded from Microsoft's update servers and kept in the local drivers folder.
A copy already in that folder is used without an internet connection.
"""

import hashlib
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

DRIVER_URL = (
    "https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/"
    "drvs/2015/11/200007904_3701fb4eafbebce8ebdff0e3139db02e4048c591.cab"
)
PACKAGE_NAME = "f200_driver_1.4.27.52404.cab"
PACKAGE_SHA256 = "5b260098041e13ab4f3c2f0ac7be7c8095b2eebf032ebcff45f541651eea3dc4"
SETUP_SHA256 = "89e892cbe57b544139aef231b4564d47e0e341f5081120688dd1025f9b5a9fe5"
DRIVERS_DIR = Path(__file__).resolve().parents[2] / "drivers"


def is_driver_installed():
    """Return whether the Intel Depth Camera Manager is installed."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\RealSenseDCM",
        ):
            return True
    except OSError:
        return False


def _has_hash(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == expected


def _download(destination, progress):
    temporary = destination.with_suffix(".part")
    try:
        with urllib.request.urlopen(DRIVER_URL, timeout=30) as response:
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            with temporary.open("wb") as file:
                while chunk := response.read(1024 * 256):
                    file.write(chunk)
                    received += len(chunk)
                    if total:
                        progress(received * 100 // total)
        if not _has_hash(temporary, PACKAGE_SHA256):
            raise OSError("The downloaded file is not the expected driver.")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_installer(progress=lambda percent: None, drivers_dir=DRIVERS_DIR):
    """Return the verified Intel installer, downloading it only if necessary."""
    drivers_dir = Path(drivers_dir)
    drivers_dir.mkdir(parents=True, exist_ok=True)
    setup = drivers_dir / "setup.exe"
    if _has_hash(setup, SETUP_SHA256):
        return setup

    package = drivers_dir / PACKAGE_NAME
    if not _has_hash(package, PACKAGE_SHA256):
        try:
            _download(package, progress)
        except OSError as exc:
            raise OSError(
                "Could not download the driver: {}\n\nIf you have a copy of {}, "
                "place it in this folder and try again:\n{}".format(
                    exc, PACKAGE_NAME, drivers_dir
                )
            ) from exc

    expand = Path(os.environ["SystemRoot"]) / "System32" / "expand.exe"
    result = subprocess.run(
        [str(expand), str(package), "-F:setup.exe", str(drivers_dir)],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode != 0 or not _has_hash(setup, SETUP_SHA256):
        raise OSError("Could not extract the driver installer.")
    return setup


def launch_installer(setup):
    """Start Intel's installer; Windows asks for administrator permission."""
    os.startfile(str(setup))
