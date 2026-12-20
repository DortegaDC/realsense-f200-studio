# Python API guide

The public API reads shots with `Frame` and recordings with `Sequence`, or either one
with `open_file`. It also provides `convert_folder`, `import_folders`, and
`export_video`. It does not need a camera.

## Install

From the project directory:

```powershell
python -m pip install -e .
```

## Read a shot

A `Frame` is created from the `.f200shot` file written by the application's
**Take shot** button:

```python
from f200_studio import Frame

frame = Frame(r"examples\data\synthetic-motion.f200shot")
print(frame.width, frame.height)
print(frame.has_rgb, frame.has_ir, frame.has_depth, frame.has_xyz)

rgb_bgr = frame.get_rgb()
ir = frame.get_ir()
depth_preview = frame.get_depth()
depth_values = frame.get_depth_data()
xyz_lab_bgr = frame.get_xyz()
```

Image getters return OpenCV-compatible NumPy arrays; color images use OpenCV's
BGR channel order. A stream that is not present is reported by its `has_*`
property and its getter returns `None`. `get_depth()` returns the display
visualization; `get_depth_data()` returns the original uint16 depth matrix.
Use `frame.depth_scale_m_per_unit` to convert stored depth units to meters when
the shot metadata provides a scale.

## Measure real distances

```python
point = frame.measure(320, 240)  # x, y in the infrared, depth, or XYZ image
if point is not None:            # None: no valid depth there
    print(point.distance_mm)     # Straight line from the camera
    print(point.depth_mm)        # Only forward from the camera

nearest, farthest = frame.measure_extremes()
if nearest is not None:
    print(nearest.x, nearest.y, nearest.distance_mm)
```

The color image comes from another camera, so its pixels are different:

```python
point = frame.measure_color(300, 200)    # x, y in the color image
position = frame.color_position(nearest)  # Where that point is in the color image
```

`frame.can_measure` is False when the file has no raw depth or scale.
`frame.can_measure_color` is False when it does not include the relation between both
cameras, as in older files.

## Choose how depth is shown

`DepthView` selects which distances receive the colors of `get_depth`:

```python
from f200_studio import DepthView

view = DepthView("window", center_mm=450, width_mm=40, contours=True)
view.contour_at_mm = 450   # Main line, in magenta
view.contour_step_mm = 5   # Separation of the others
image = frame.get_depth(view)  # OpenCV image (BGR)
```

`frame.draw_contours("rgb", view)` draws those lines over the color image, and `"ir"`
over the infrared one.

The lines are counted forward from the camera. `view.contour_tilt_deg` and
`view.contour_turn_deg` (from -90 to 90) change that direction, around the point in front
of the camera at `view.contour_pivot_mm`. For a camera that looks 35 degrees below the
horizontal, a tilt of 55 gives heights over the floor.

The modes are `"auto"`, `"window"`, and `"fixed"` (200 to 1200 mm). With
`hide_outside=True`, the other distances are black instead of gray.

## Get the point cloud

```python
cloud = frame.get_point_cloud("plain", DepthView("window", 450, 200, hide_outside=True))
print(cloud.points)  # float32, N x 3 millimeters: X right, Y down, Z forward
print(cloud.colors)  # uint8, N x 3 in BGR order
```

The first argument is `"plain"`, `"image"` (color camera), `"infrared"`,
`"distance"`, or `"xyz"` (the colors of `get_xyz`); `frame.point_cloud_colorings` contains those that the file allows.
`step=2` uses one of every two pixels in each direction. The result is `None` without
raw depth. With `contours=True` in the view, `cloud.contours.ends` contains the lines.
If `frame.depth_intrinsics` is `None`, the positions are only approximate.

## Read a sequence

`Sequence` opens the `.f200video` file created by **Record**:

```python
from f200_studio import Sequence

with Sequence(r"examples\data\synthetic-motion.f200video") as sequence:
    print(sequence.frame_count, sequence.width, sequence.height, sequence.fps)

    success, frame = sequence.read()
    while success:
        image = frame.get_rgb()
        success, frame = sequence.read()

    frame_5 = sequence.get_frame(5)  # Frame indices start at zero
```

`read()` returns `(success, frame)`, following the familiar shape of
`cv2.VideoCapture.read()`. Iteration yields frames until the sequence ends;
`get_frame(index)` supports random access. Sequence metadata includes frame
count, frame dimensions, and frame rate when recorded. Out-of-range and
unavailable stream behavior is documented by the API methods and properties.

The XYZ visualization needs depth intrinsics/calibration. Older recordings
without those values can still provide their stored RGB, IR, and depth data;
XYZ is unavailable for those frames.

`sequence.timestamps_ms` contains the capture time of each frame. Images are read
directly from the file, without extracting it. Close the sequence, or use `with`,
before moving or deleting the file.

## Open either type

`open_file` checks the content and returns a `Frame` for a shot or a `Sequence` for a
recording:

```python
from f200_studio import Frame, open_file

content = open_file("session.f200video")
if isinstance(content, Frame):
    print("Shot", content.size)
else:
    print("Recording", content.frame_count)
```

`content.metadata` contains the information saved with the images, including
`software` (the version that created the file) and `camera_options`.

## Export an ordinary video

```python
from f200_studio import export_video

export_video("session.f200video", "session.avi", stream="rgb")
```

`stream` can be `rgb`, `ir`, `depth`, or `xyz`. For `depth`, `depth_view` accepts a
`DepthView`.

## Files from version 1.0

`Frame` and `Sequence` also accept the folders written by version 1.0. To convert
one to a single file, without changing the original folder:

```python
from f200_studio import convert_folder

new_file = convert_folder(r"recordings\f200_20261113_201331")
```

To convert every recording and shot inside a folder:

```python
from f200_studio import import_folders

result = import_folders(r"D:\old recordings", "recordings")
print(result.imported, result.already_imported, result.failed)
```

`convert_folder` also recovers the `.partial` folder left by an interrupted
recording.

Changes from the 1.0 API: the `directory` attribute is now `path`, and
`get_depth()` is always calculated from the raw depth when it is available.

## File format

Both file types are ordinary ZIP files. To inspect one, copy it and change the
extension of the copy to `.zip`.

| `.f200video` | Content |
| --- | --- |
| `recording.json` | Size, frame count, calibration, and camera options |
| `timestamps.csv` | `frame,elapsed_ms` |
| `rgb/00000000.jpg` | Color images (JPEG, quality 90) |
| `ir/00000000.jpg` | Infrared images (JPEG, quality 90) |
| `depth/00000000.png` | Original uint16 depth, lossless |

A `.f200shot` contains `metadata.json` and lossless `rgb.png`, `ir.png`,
`depth.png`, and, when calibration is available, `xyz.png`.

Two values in the JSON files identify versions: `format_version` is the version of
the file format (2), and `software` is the app that created the file, such as
`F200 Studio 2.0.0`. Version 1.0 files do not have `software`.

## Examples

The scripts and notebooks render images rather than only printing metadata:

- [Single frame script](../examples/show_frame.py)
- [Single frame notebook](../examples/show_frame.ipynb)
- [Sequence playback script](../examples/play_sequence.py)
- [Sequence playback notebook](../examples/play_sequence.ipynb)

## UML model

The diagram shows how files are read. Measuring, `DepthView`, and the point cloud are
only described in this guide.

- [Class diagram image](uml/f200_api_classes.png)
- [Editable XMI model](uml/f200_api_classes.xmi)
