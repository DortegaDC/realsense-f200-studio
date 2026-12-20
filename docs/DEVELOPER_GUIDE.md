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
  live_camera.py     LiveCamera: images and settings of the connected camera
  camera_settings.py Camera settings and their explanations
  driver.py          Intel driver download and installation
  _camera/           Bundled librealsense and pyrealsense
  gui.py             F200App: the main window and its commands
  measure.py         Real distances and nearest and farthest points
  depth_view.py      DepthView: distances and colors
  contours.py        Contour lines
  point_cloud.py     3D points of a frame and their colors
  color_alignment.py Relation between color and depth pixels
  player.py          Player: playback clock and position
  ui/                Widgets, dialogs, and background tasks of the window
  i18n.py            Spanish translation
  preferences.py     Language, layout, and recent files (settings.json)
  recording.py       Frame recording
  storage.py         Single-file format for recordings and shots
  convert.py         Import of 1.0 folders and AVI export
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

Local `native/` SDK checkouts, `.runtime/`, `drivers/`, `.venv/`, and personal `recordings/` are
excluded by `.gitignore`; generated synthetic sample data under
`examples/data/` is intentionally included.

## How the application works

`F200App` connects widgets with classes that know nothing about the interface:

- `LiveCamera` reads the camera, `Player` plays a `Sequence`, and `RecordingWriter`
  saves images. Each one can be used and debugged alone.
- All of them provide the image to show as a `Frame`, so the window does not
  depend on where it comes from.
- `F200App.mode` is what the window shows: `IDLE`, `LIVE`, `PLAYBACK`, or `SHOT`.
  `close_source` always returns to `IDLE` before something else is opened.
- The classes in `ui` do not change the camera or files: they call the functions
  that `F200App` gives them. `BackgroundTask` runs slow work in a thread.
- `ImageView` handles the mouse and draws marks. `ui/scenes.py` calculates the image:
  `FlatScene` for pictures and `CloudScene` for 3D. They do not use Tk, so tests can
  check them without a window. Add another kind of view as a new scene.
- `DepthView` is shared by the depth image, the point cloud, and `ViewOptions`.
- While recording, the window skips drawing an image after a slow one, so that no
  image is lost (`_must_skip_drawing`).
- `LiveCamera` loads the camera library when it is created. Nothing else may
  import it, because the app must work without the driver and the camera.

Write interface texts in English inside `tr("...")` and add the Spanish text to
`i18n.py`; a test checks that none is missing or unused. To add a camera setting,
add it to `CAMERA_SETTINGS`.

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
- `develop` contains work on the next version.
- Tags such as `v1.0.0` mark published versions and are never moved.

Fix a problem of the published version on `main`, publish it as `v2.0.1`, and merge
`main` into `develop`. When the next version is ready, update the version and the
download link in `README.md`, merge `develop` into `main`, and tag it.

Recordings and shots store a `format_version` in their JSON file, and the app version
that created them in `software`. The app version is `__version__` in `__init__.py`; keep
`pyproject.toml` equal. Version 1.0 wrote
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
