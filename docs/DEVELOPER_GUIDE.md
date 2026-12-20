# Developer guide

## Requirements

For the API, GUI playback, tests, and synthetic examples:

- Windows 10 or later (the GUI uses Tkinter).
- 64-bit Python 3.11 or 3.12 (3.11 is the version used for project validation).
- Tkinter for the desktop application.

The Intel camera driver is only required for live F200 camera access.

## Clone and install

After the repository has been published, clone it and create an isolated
environment:

```powershell
git clone https://github.com/DortegaDC/realsense-f200-studio.git
Set-Location realsense-f200-studio
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The editable install lets changes under `src/f200_studio` take effect without
reinstalling. Run the application and tests with:

```powershell
python -m f200_studio
python -m pytest
```

Users can also launch the desktop app by double-clicking `Run F200 Studio.bat`.

Open the notebooks in VS Code with its Jupyter extension, or start Jupyter
Notebook with `jupyter notebook`.

## Project structure

```text
src/f200_studio/
  api.py             Frame and Sequence public API
  camera.py          Depth colors and camera library setup
  driver.py          Intel driver download and installation
  _camera/           Bundled librealsense and pyrealsense
  gui.py             Tkinter desktop application
  recording.py       Frame recording
  storage.py         Single-file format for recordings and shots
  convert.py         Conversion of 1.0 folders and AVI export
  xyz.py             XYZ/Lab visualization helpers
  __main__.py        python -m f200_studio entry point
examples/
  data/              Small synthetic shots and sequences
  *.py               Image display examples
  *.ipynb            Notebook versions of the examples
docs/                User, API, and developer guides
docs/uml/            API class diagram and editable UML/XMI model
tests/               Camera-free tests
```

Local `native/` SDK checkouts, `.runtime/`, `drivers/`, `.venv/`, and personal `grabaciones/` are
excluded by `.gitignore`; generated synthetic sample data under
`examples/data/` is intentionally included.

## Examples and synthetic sample data

Run the visual examples from the repository root:

```powershell
python examples/show_frame.py
python examples/play_sequence.py
```

They display their selected streams in OpenCV windows; press **q** to close.
The short sample media was generated deterministically by the project and is
not camera footage. No camera is accessed while generating or displaying it.

## Versions and branches

- `main` contains the stable version that users download.
- `develop` contains work on the next version, 2.0.
- Tags such as `v1.0.0` mark published versions and are never moved.

Fix a 1.x problem on `main`, publish it as `v1.0.1`, and merge `main` into
`develop`. When 2.0 is ready, merge `develop` into `main` and tag it `v2.0.0`.

Recordings and shots store a `format_version` in their JSON file. Version 1.0 wrote
folders with version 1; 2.0 writes single files with version 2 and still reads
version 1. The 1.0 samples in `tests/data/v1` check this: do not regenerate them.
If the format changes again, increase the version and keep the older readers.

## Launcher and camera components

`Run F200 Studio.bat` does not use `.venv`. It creates a relocatable Python in
`.runtime` with the versions pinned in `requirements-app.txt`, and reinstalls when
that file changes. Keep those pins consistent with `pyproject.toml`.

`src/f200_studio/_camera` contains the prebuilt librealsense library and
`pyrealsense` binding, with their licenses. The binding only works with 64-bit
Python 3.11. To use another build of the native library, set:

```powershell
$env:PYRS_INCLUDES = "C:\path\to\librealsense\include\librealsense"
$env:PYRS_LIBS = "C:\path\to\librealsense\build\Release"
```

`PYRS_INCLUDES` must directly contain `rs.h`, and `PYRS_LIBS` must contain the
matching `realsense.dll`.

`driver.py` finds, downloads, and verifies Intel's driver installer.

Do not commit the Intel camera driver or personal recordings to the
repository.
