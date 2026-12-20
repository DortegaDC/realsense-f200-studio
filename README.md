# RealSense F200 Studio

F200 Studio is a small Windows desktop application for viewing Intel RealSense
F200 streams and recordings, plus a Python API for reading saved frames and
sequences. The playback application and API do **not** require a camera, camera
drivers, or the legacy RealSense SDK.

## What it can do

- View color, infrared, depth, and 3D, one at a time.
- See small depth differences around any distance, with contour lines at any angle.
- Turn, move, and zoom a 3D point cloud, with or without colors.
- Adjust the depth and color settings of the camera, with an explanation of each.
- Use it in Spanish or English.
- Measure real distances: nearest, farthest, or at the mouse pointer.
- Record a camera session and replay it, including pausing and moving by frame.
- Save each recording (`.f200video`) or shot (`.f200shot`) as a single file that
  includes the original uint16 depth data.
- Export recordings as ordinary AVI videos, and import 1.0 folders.
- Read shots and recordings through the camera-independent `Frame` and
  `Sequence` Python API.
- Run the included synthetic examples without F200 hardware.

## Download and run

Requirements: 64-bit Windows 10 or later. You do **not** need to install Python.

1. Download the stable version:
   [F200 Studio 2.1.0 (ZIP)](https://github.com/DortegaDC/realsense-f200-studio/archive/refs/tags/v2.1.0.zip).
   Extract the whole folder.
2. Double-click [`Run F200 Studio.bat`](<Run F200 Studio.bat>).
3. To try it without a camera, select **Archivo > Abrir** (Ctrl+O) and open a file from
   `examples\data`. The app starts in Spanish; **Ver > Idioma > English** changes it.

The first launch needs an internet connection: it downloads a private copy of
Python and the app's components into `.runtime`, inside the same folder. Later
launches work offline. You can move or rename the folder, or copy it complete to
another computer, without reinstalling anything.

**If you used version 1.0:** select **File > Import version 1.0 folders** and choose
the folder that contains your recordings. The originals are not changed. Version 1.0
cannot open the files of later versions.

To use a camera, its Intel driver must also be installed. If it is missing,
**Start camera** offers to install it; see
[camera support](docs/USER_GUIDE.md#camera-support).

To install and launch manually instead, with your own Python 3.11 (3.12 works for
everything except the live camera):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
python -m f200_studio
```

In the application, select **File > Open** to open a recording or a shot; the camera
and its driver are not needed for this. Sample data is in
[`examples/data/`](examples/data/). To run the desktop application from the
installed command instead, use `f200-studio`.

## Use the Python API

```python
from f200_studio import Frame, Sequence

frame = Frame(r"examples\data\synthetic-motion.f200shot")
print(frame.has_rgb, frame.has_depth)
rgb = frame.get_rgb()                 # OpenCV image (BGR)
depth = frame.get_depth_data()        # NumPy uint16 depth values

sequence = Sequence(r"examples\data\synthetic-motion.f200video")
print(sequence.frame_count, sequence.width, sequence.height)
ok, first_frame = sequence.read()     # Similar to cv2.VideoCapture.read()
```

The API works with saved files and does not import the RealSense binding.
See the two visual Python examples and notebooks:

- [Show a single shot](examples/show_frame.py) and
  [show_frame.ipynb](examples/show_frame.ipynb)
- [Play a sequence](examples/play_sequence.py) and
  [play_sequence.ipynb](examples/play_sequence.ipynb)
- [API guide](docs/API_GUIDE.md)
- [UML class diagram](docs/uml/f200_api_classes.png) and
  [editable UML model](docs/uml/f200_api_classes.xmi) of the classes that read files

The bundled sample data is synthetic, clearly labeled as such, and contains
no footage of a person or real camera capture.

## Hardware and system requirements

Camera-free playback needs no driver. Live viewing and recording need an F200 on a
USB 3.0 port and Intel's driver. The open-source camera library is
[included](src/f200_studio/_camera/README.md). Intel's proprietary driver is not,
because its license does not allow this project to redistribute it; the app
downloads it from Microsoft when needed. See the
[user guide](docs/USER_GUIDE.md#camera-support).

## Develop and test

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

See the [developer guide](docs/DEVELOPER_GUIDE.md) for the project layout,
editable installation, examples, and optional camera setup.

## Project layout

```text
src/f200_studio/       Application and importable API package
examples/              Visual examples, notebooks, and synthetic data
docs/                  User, API, and developer documentation
tests/                 Offline API and sample-data tests
pyproject.toml         Build configuration and dependencies
```

## License

This project is distributed under the MIT License; see [LICENSE](LICENSE).
