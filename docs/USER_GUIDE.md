# F200 Studio user guide

## Running the application without a camera

Install Python 3.11 or 3.12 (64-bit) from python.org and make sure its
installer includes **Tcl/Tk**. For the simplest launch, double-click
`Run F200 Studio.bat` in the project folder. On first run it creates a local
virtual environment and installs the app dependencies; subsequent runs open
the app directly without a console window. The first run normally needs an
internet connection to download dependencies.

You can also install and launch manually:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m f200_studio
```

**Load Video** opens a previously recorded sequence. Select a folder containing
the recording metadata and frames. **Load Shot** opens a saved still shot
folder. The sample recordings and shots under `examples/data` can be used
without hardware.

## Camera support

Live view and recording require all of the following:

- An Intel RealSense F200 connected to a USB 3.0 port.
- A Windows driver that supports the F200.
- The legacy Intel RealSense SDK and a compatible `pyrealsense` binding.
- The native SDK headers and libraries configured for that binding.

The F200/SDK generation is discontinued. Its driver and binding are not
installed by `pip install -e .`, and current RealSense SDK packages do not
necessarily support the F200. The application remains useful for loading
recordings if any of these camera components are absent.

When the old binding is available, the app looks for the native SDK under
`native/librealsense` in the project root, or uses the `PYRS_INCLUDES` and
`PYRS_LIBS` environment variables when set. Refer to the
[developer guide](DEVELOPER_GUIDE.md#optional-legacy-camera-stack) for optional
build details.

## Controls

- The main image fills the available viewing area; the controls are grouped in
  the left-hand panel.
- If the controls do not all fit vertically, scroll the left panel. The mouse
  wheel scrolls the panel when over its controls and zooms the image when over
  the image.
- **View**: start live camera viewing.
- **Stop**: stop live viewing or playback.
- **Load Video**: select and play a previously recorded sequence.
- **Load Shot**: select and display a previously saved shot folder. Switch
  image type to view its available RGB, IR, Depth, or XYZ image.
- **REC**: while viewing live video, select a new folder name and record the
  sequence there. Stop the recording with **Stop**.
- **Shot**: save the currently displayed frame into a new shot folder. A shot
  contains `rgb.png`, `ir.png`, `xyz.png`, and `depth.png` when those streams
  are available. `depth.png` preserves the original uint16 depth values.
- **Image type**: switch among IR, RGB, Depth, and XYZ while viewing or playing.
- **Depth**: the display automatically stretches the colors across the valid
  distances in each frame. Colors can therefore vary between frames; invalid
  pixels remain black. This changes only the preview, not the raw depth data.
- **Previous / Next**: step through a loaded sequence one frame at a time.
- **Mouse wheel** over the image: zoom in or out, centered around the pointer.
  Right-click and drag to pan while zoomed. **Fit** restores the whole image.

Camera configuration controls apply to live viewing, not saved playback.

## Troubleshooting live camera support

If **View** reports that `rs.h` is missing, the application has not yet reached
the camera/device check. The F200 may work in other programs while this
application lacks the legacy librealsense development header or is looking in
the wrong folder. Set `PYRS_INCLUDES` to the directory that directly contains
`rs.h`, and `PYRS_LIBS` to the directory containing the matching native
libraries, then launch the app from that environment. A driver/runtime alone
is not sufficient for this legacy Python binding.
