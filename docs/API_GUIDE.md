# Python API guide

The public API is `f200_studio.Frame` and `f200_studio.Sequence`. It reads
existing shot/recording folders and has no dependency on the RealSense camera
binding.

## Install

From the project directory:

```powershell
python -m pip install -e .
```

## Read a shot

A `Frame` is created from the directory written by the application's **Shot**
button:

```python
from f200_studio import Frame

frame = Frame(r"examples\data\shots\sample-shot")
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

## Read a sequence

`Sequence` accepts the directory created by **REC**:

```python
from f200_studio import Sequence

with Sequence(r"examples\data\sequences\sample-sequence") as sequence:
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

## Examples

The scripts and notebooks render images rather than only printing metadata:

- [Single frame script](../examples/show_frame.py)
- [Single frame notebook](../examples/show_frame.ipynb)
- [Sequence playback script](../examples/play_sequence.py)
- [Sequence playback notebook](../examples/play_sequence.ipynb)

## UML model

- [Class diagram image](uml/f200_api_classes.png)
- [Editable XMI model](uml/f200_api_classes.xmi)
