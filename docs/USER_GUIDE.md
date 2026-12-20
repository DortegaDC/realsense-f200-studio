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

Recordings (`.f200video`) and shots (`.f200shot`) can be viewed without the camera or
its driver. The samples under `examples/data` can be used to try it.

## Files

Recordings and shots are saved in the `recordings` folder inside the app's folder,
unless you select another one when you save them. Files in `recordings` move with the
app. **When you replace the app with a newer download, copy that folder to the new
one.** Imported files are always saved there.

`.f200video` and `.f200shot` files are ordinary ZIP files: to see what is inside,
copy the file and change the extension of the copy to `.zip`. Version 1.0 cannot
open them.

While recording, frames are kept in `recordings`, in a folder ending in `.partial`. It disappears when the recording is saved. If the app or computer
stops unexpectedly, select **File > Import version 1.0 folders** and choose that
folder to recover the recorded frames.

## Camera support

Live view and recording require:

- An Intel RealSense F200 connected to a USB 3.0 port.
- Intel's camera driver (Depth Camera Manager 1.4.27.52404).

Everything else is included. If the driver is missing, **Start camera** offers to
install it; you can also select **Camera > Install camera driver**.
The app gets the installer as follows:

1. It uses the copy in the `drivers` folder, if there is one.
2. Otherwise, it downloads the driver from Microsoft's update servers, verifies
   it, and keeps it in `drivers`.

It then opens Intel's installer, which needs administrator permission. When it
finishes, reconnect the camera and select **Start camera**.

**Keep a copy of the `drivers` folder.** The F200 is discontinued, so the download
could disappear. With `f200_driver_1.4.27.52404.cab` in that folder, the driver can
be installed without internet. The folder is excluded from Git because Intel's
license does not allow the driver to be republished.

## The window

The app starts in Spanish. Select **Ver > Idioma > English** to change it. This
guide uses the English names.

| Area | What it contains |
| --- | --- |
| Menus | Files, image and language options, camera, and help |
| Left panel | **Start camera** and the camera settings. Hide it with **P** |
| Above the image | Image type: Color, Infrared, Depth, or 3D, and its options |
| Below the image | Recording controls for the camera, or the timeline of a recording |

### View files

Select **File > Open** (Ctrl+O). The app detects whether the file is a recording or
a shot. This does not need the camera or its driver. **Open recent** lists the last
files used, with their folders.

For a recording, use the buttons or drag the timeline. The left panel shows the
camera settings that were used, and the bar at the bottom of the window shows
the version of F200 Studio that created the file.

### Record and take shots

1. Select **Start camera**.
2. Select **Record**. Recording starts at once: the image gets a red border and a
   sign with the elapsed time.
3. Select **Stop recording**, and then enter a name or select **Discard**.

**Change** selects another folder. The app proposes the same one the next time.

**Take shot** keeps the image shown at that moment, and then asks for a name or
**Discard**. It also works with a recording, playing or paused, and while recording
without interrupting it. Shots include the original uint16 depth values.

### Camera settings

Rest the pointer on a setting to see what it does, its range, and its initial
value. **Color image** contains the settings of the color camera. It opens by itself in
**Color** and in **3D** with those colors, and you can open it in any other image. **Restore
default settings** returns all of them to their initial values. The exposure and
the white balance can only be changed after turning off their automatic setting.

### Image

- The mouse wheel zooms at the pointer. Drag with the right button to move the
  image. **Fit** shows all of it again.

### Depth

Colors go from blue (near) to red (far), and the scale at the right shows their
distances. Points without a valid distance are black. Above the image, select which
distances receive the colors:

| Option | Use |
| --- | --- |
| **Automatic** | See the whole scene. The colors adapt to each image, so the same distance can change color |
| **Window** | See small differences around one distance. Click an object or change **Distance**, and reduce **Depth** to see more detail |
| **Fixed scale** | Compare images: each distance from 200 to 1200 mm always has the same color |

- **Hide the rest** removes what is outside the window or the fixed scale. Otherwise,
  it is gray.

These options only change what is shown, never the saved depth values. The scale uses
the distance forward from the camera; **Measure** shows the straight line to the
point, which is longer away from the center of the image.

### 3D

**3D** shows every depth point in its real position.

| Mouse | Action |
| --- | --- |
| Drag with the left button | Turn |
| Drag with the right or middle button | Move |
| Wheel | Zoom at the pointer |

**Front**, **Side**, and **Top** show the visible points from there, centered, and
**Fit** returns to the start. You can turn and zoom live, while playing, in pause, or with a shot. While the
image moves, it uses a quarter of the points to be fast.

Points can have no color (light and shadow), the color of the color camera, the
infrared brightness, colors by distance, or **XYZ**, where each position in space has
its own color (X from green to red, Y from blue to yellow, Z from dark to light). The options of **Depth** also work here:
for example, **Window** with **Hide the rest** keeps only one object.

Files from version 1.0 do not include the calibration. Their 3D shape is approximate,
and they cannot use the color camera or XYZ.

### Real distances

The **Measure** check boxes, above the image, show distances in millimeters. They stay
on, and work live and with recordings and shots, until you clear them:

- **Nearest** (C) and **Farthest** (L) always mark those points. They are found again
  in every image, so they follow the scene when the camera or the objects move.
- **Distance at the pointer** (D) shows the distance to what is under the mouse, as
  you move it.

**Contour lines**, beside them, joins the points at the same distance, like on a map.
They can be shown over any image. **Position** is the distance of the main line, in
magenta, and **Separation** the distance between one line and the next. Where the
depth jumps, such as at the edge of an object, there are no lines.

With **Tilt** and **Rotation** at 0°, the distance is counted forward from the camera.
Change them to count it in another direction. For example, if the camera looks down at
a table, tilt the lines until none crosses the empty table: then each line joins points
at the same height over it. The main line turns around the point in front of the camera
where it was. Files from version 1.0 do not include the calibration, so their angles are
approximate.

To change a number, such as **Position** or the **Distance** of the window, drag up or
down over it, or click it, type the exact value, and press Enter (Esc cancels). The
wheel and the up and down arrows change it by 1. Hold Shift for changes 10 times
larger.

The measured distance is the straight line from the depth camera to the point. Each measurement
uses the median of 5 x 5 points, and the nearest and farthest points ignore isolated
errors and the edges of objects.

The color image comes from another camera. Its points are matched with a calibration
that older files do not include; measure those files in the other images.

### Other commands

- **File > Export video (AVI)** saves the selected image type of the open recording
  as an ordinary video for other programs. It includes the contour lines, and
  depth uses the selected options. The 3D
  view cannot be exported.
- **File > Import version 1.0 folders** converts a recording or shot folder from
  version 1.0, or every one inside a folder. The originals are not changed, and
  importing them again does not create duplicates.
- **File > Show my files** opens the folder where files are being saved.

### Keyboard

| Key | Action |
| --- | --- |
| Ctrl+O | Open a recording or shot |
| R | Start or stop recording |
| S | Take a shot |
| Space | Play or pause |
| Left, right | Previous or next frame |
| 1 to 4 | Image type |
| C, L, D | Show the nearest point, the farthest point, or the distance at the pointer |
| F | Show the whole image |
| P | Show or hide the left panel |
| Ctrl+E | Export the recording as video |
| F1 | Show this list |

## Troubleshooting

- **The first launch fails:** check the internet connection and run the file again.
  If you downloaded a ZIP, extract it completely first.
- **The folder path is too long:** move the folder somewhere shorter, such as
  `C:\F200 Studio`. Its full path must not exceed 120 characters.
- **Windows shows a security warning:** this can appear for files downloaded from
  the internet. Select **More info > Run anyway** if you trust the source.
- **The camera cannot be started:** use a USB 3.0 port, and close other programs
  that use it. If it worked before, unplug it and plug it in again.
- **To repair the app:** close it, delete the `.runtime` folder, and launch again.
