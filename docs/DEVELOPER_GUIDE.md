# Developer guide

## Requirements

For the API, GUI playback, tests, and synthetic examples:

- Windows 10 or later (the GUI uses Tkinter).
- 64-bit Python 3.11 or 3.12 (3.11 is the version used for project validation).
- Tkinter for the desktop application.

The RealSense SDK, camera driver, and `pyrealsense` binding are not required
unless developing or testing live F200 camera access.

## Clone and install

After the repository has been published, clone it and create an isolated
environment:

```powershell
git clone https://github.com/<account>/realsense-f200-studio.git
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
  camera.py          Optional legacy RealSense access
  gui.py             Tkinter desktop application
  recording.py       Sequence and shot persistence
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

Local `native/` SDK checkouts, `.venv/`, and personal `grabaciones/` are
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

## Optional legacy camera stack

F200 live capture is separate from the installable camera-free API. The
repository does not redistribute the discontinued SDK, driver, native
libraries, or third-party binding. Obtain SDK components from an authorized
source and verify that they support the F200 and your Windows installation.

The `camera-build` extra installs the build tools used by the legacy binding:

```powershell
python -m pip install -e ".[camera-build]"
```

Configure the paths required by your locally obtained SDK/binding. For example:

```powershell
$env:PYRS_INCLUDES = "C:\path\to\librealsense\include\librealsense"
$env:PYRS_LIBS = "C:\path\to\librealsense\build\Release"
```

`PYRS_INCLUDES` must be the exact directory containing `rs.h`, not merely its
parent `include` directory. `PYRS_LIBS` must point to the compatible native
library directory. The app checks for `rs.h` under the repository's
`native/librealsense/include/librealsense` by default. Camera drivers and the
runtime used by other applications do not necessarily install these legacy
development headers or the matching Python binding.

Do not commit SDK binaries, camera drivers, or personal recordings to the
repository.
