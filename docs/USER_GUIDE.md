# F200 Studio user guide

## Running the application without a camera

Double-click `Run F200 Studio.bat` in the project folder. Python does not need to
be installed. The first launch needs an internet connection to download the app's
components into `.runtime`; later launches work offline. The folder can be moved,
or copied complete to another computer.

You can also install and launch manually with your own Python 3.11:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m f200_studio
```

**Load Video** opens a recording (`.f200video`) and **Load Shot** opens a single
saved frame (`.f200shot`). Each one is a single file. The samples under
`examples/data` can be used without hardware.

## Files

Recordings, shots, and imported files are saved in the `recordings` folder inside
the app's folder, so they move with it. **When you replace the app with a newer
download, copy that folder to the new one.**

`.f200video` and `.f200shot` files are ordinary ZIP files: to see what is inside,
copy the file and change the extension of the copy to `.zip`. Version 1.0 cannot
open them.

While recording, frames are kept there in a folder ending in `.partial`. It disappears when the recording is saved. If the app or computer
stops unexpectedly, select **Import 1.0 Folders** and choose that folder to recover the
recorded frames.

## Camera support

Live view and recording require:

- An Intel RealSense F200 connected to a USB 3.0 port.
- Intel's camera driver (Depth Camera Manager 1.4.27.52404).

Everything else is included. If the driver is missing, **View** offers to install
it; you can also select **Install camera driver** at the bottom of the left panel.
The app gets the installer as follows:

1. It uses the copy in the `drivers` folder, if there is one.
2. Otherwise, it downloads the driver from Microsoft's update servers, verifies
   it, and keeps it in `drivers`.

It then opens Intel's installer, which needs administrator permission. When it
finishes, reconnect the camera and select **View**.

**Keep a copy of the `drivers` folder.** The F200 is discontinued, so the download
could disappear. With `f200_driver_1.4.27.52404.cab` in that folder, the driver can
be installed without internet. The folder is excluded from Git because Intel's
license does not allow the driver to be republished.

## Controls

- The main image fills the available viewing area; the controls are grouped in
  the left-hand panel.
- If the controls do not all fit vertically, scroll the left panel. The mouse
  wheel scrolls the panel when over its controls and zooms the image when over
  the image.
- **View**: start live camera viewing.
- **Stop**: stop live viewing or playback.
- **Load Video**: select and play a previously recorded sequence.
- **Load Shot**: select and display a previously saved shot. Switch
  image type to view its available RGB, IR, Depth, or XYZ image.
- **REC**: enter a name and start recording. Select **Stop REC** to finish and create
  the `.f200video` file.
- **Shot**: enter a name to save the currently displayed frame as a `.f200shot` file.
  It preserves
  the original uint16 depth values.
- **Export Video (AVI)**: save the selected image type of the open recording as an
  ordinary video for other programs.
- **Import 1.0 Folders**: select a recording or shot folder from version 1.0, or a
  folder that contains several, to import them all as single files. The originals
  are not changed, and importing them again does not create duplicates.
- **Show My Files**: open the `recordings` folder.
- **Image type**: switch among IR, RGB, Depth, and XYZ while viewing or playing.
- **Depth**: the display automatically stretches the colors across the valid
  distances in each frame. Colors can therefore vary between frames; invalid
  pixels remain black. This changes only the preview, not the raw depth data.
- **Previous / Next**: step through a loaded sequence one frame at a time.
- **Mouse wheel** over the image: zoom in or out, centered around the pointer.
  Right-click and drag to pan while zoomed. **Fit** restores the whole image.

Camera configuration controls apply to live viewing, not saved playback.

## Troubleshooting

- **The first launch fails:** check the internet connection and run the file again.
  If you downloaded a ZIP, extract it completely first.
- **The folder path is too long:** move the folder somewhere shorter, such as
  `C:\F200 Studio`. Its full path must not exceed 120 characters.
- **Windows shows a security warning:** this can appear for files downloaded from
  the internet. Select **More info > Run anyway** if you trust the source.
- **View cannot start the camera:** use a USB 3.0 port, reconnect the camera, and
  close other programs that use it.
- **To repair the app:** close it, delete the `.runtime` folder, and launch again.
