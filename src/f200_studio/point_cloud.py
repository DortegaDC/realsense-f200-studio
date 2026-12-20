"""Convert a frame to a cloud of 3D points with colors."""

from dataclasses import dataclass

import numpy as np

from .contours import DARK_COLOR, LIGHT_COLOR, contour_segments, smooth_depth
from .depth_view import DepthView
from .xyz import pixel_rays

PLAIN, IMAGE, INFRARED = "plain", "image", "infrared"
DISTANCE, XYZ = "distance", "xyz"

PLAIN_COLOR = (214, 208, 200)  # BGR
NO_IMAGE_COLOR = (90, 90, 90)  # Points that the color camera does not see.
LIGHT = np.array([-0.55, -0.65, -0.6], np.float32)  # From above, beside the camera.


def typical_intrinsics(width, height):
    """Return an approximate F200 calibration for files that do not include it."""
    focal = 475.0 * width / 640.0
    return {
        "width": width, "height": height, "ppx": width / 2, "ppy": height / 2,
        "fx": focal, "fy": focal, "model": 0, "coeffs": [0.0] * 5,
    }


@dataclass(frozen=True)
class CloudContours:
    """Contour lines in space, as short straight pieces.

    ``ends`` is a float32 array of N x 2 x 3 millimeters, and ``is_main`` selects the
    pieces of the main line. ``color`` is the BGR color of the others.
    """

    ends: np.ndarray
    is_main: np.ndarray
    color: tuple


@dataclass(frozen=True)
class PointCloud:
    """Points seen by the depth camera.

    ``points`` is a float32 array of N x 3 millimeters: X to the right, Y down, and
    Z forward from the camera. ``colors`` is a uint8 array of N x 3 in BGR order.
    ``pixels`` is the position of each point in the depth image, as
    ``y * width + x``, in increasing order. ``step`` is the separation of the
    pixels that were used. ``contours`` is None unless they were requested.
    """

    points: np.ndarray
    colors: np.ndarray
    pixels: np.ndarray
    width: int
    step: int
    contours: CloudContours | None = None


def available_colorings(frame):
    """Return the colorings that can be used with the images of a frame."""
    if not frame.can_measure:
        return ()
    available = [PLAIN]
    if frame.has_rgb and frame.can_measure_color:
        available.append(IMAGE)
    if frame.has_ir:
        available.append(INFRARED)
    available.append(DISTANCE)
    if frame.has_xyz:
        available.append(XYZ)
    return tuple(available)


def create_point_cloud(frame, coloring=PLAIN, view=None, step=1):
    """Return the ``PointCloud`` of a frame, using one of every ``step`` pixels.

    ``view`` is a ``DepthView``: it selects the distances and adds contour lines
    with any coloring.
    """
    if coloring not in available_colorings(frame):
        raise ValueError("This frame cannot be shown in 3D with those colors.")
    view = view or DepthView()
    scale = frame.depth_scale_m_per_unit
    intrinsics = frame.depth_intrinsics or typical_intrinsics(frame.width, frame.height)
    ray_x, ray_y = (ray[::step, ::step] for ray in pixel_rays(intrinsics))
    depth = frame.get_depth_data()[::step, ::step]

    shown = depth > 0
    outside = view.outside(depth, scale)
    if outside is not None and view.hide_outside:
        shown &= ~outside
    rows, columns = np.nonzero(shown)
    z = depth[rows, columns] * np.float32(scale * 1000.0)
    x, y = ray_x[rows, columns], ray_y[rows, columns]

    if coloring == PLAIN:
        colors = _shaded_colors(depth, scale, ray_x, ray_y)[rows, columns]
    elif coloring == IMAGE:
        colors = _image_colors(frame, x, y, z)
    elif coloring == INFRARED:
        colors = _infrared_colors(frame.get_ir()[::step, ::step][rows, columns])
    elif coloring == XYZ:
        colors = frame.get_xyz()[::step, ::step][rows, columns]
    else:
        colors = view.colorize(depth, scale, contours=False)[rows, columns]

    # The distance coloring already shows in gray what is outside.
    if outside is not None and not view.hide_outside and coloring != DISTANCE:
        colors[outside[rows, columns]] //= 3
    return PointCloud(
        points=np.column_stack([x * z, y * z, z]).astype(np.float32),
        colors=colors,
        pixels=rows * step * frame.width + columns * step,
        width=frame.width,
        step=step,
        contours=(
            _contours(np.ascontiguousarray(depth), scale, ray_x, ray_y, view, coloring)
            if view.contours
            else None
        ),
    )


def _contours(depth, scale, ray_x, ray_y, view, coloring):
    """Return the lines in space, only at the distances that are shown."""
    segments = contour_segments(
        depth, scale, view.contour_step_mm, view.contour_at_mm
    )
    z = np.repeat(segments.distance_mm[:, None], 2, axis=1)
    ends = np.stack(
        [segments.interpolate(ray_x) * z, segments.interpolate(ray_y) * z, z], axis=-1
    ).astype(np.float32)
    shown = np.ones(len(ends), bool)
    if view.hides_outside:
        limits = view.range_of(depth, scale)
        shown = (z[:, 0] >= limits.near_mm) & (z[:, 0] <= limits.far_mm)
    color = DARK_COLOR if coloring in (PLAIN, DISTANCE) else LIGHT_COLOR
    return CloudContours(ends[shown], segments.is_main[shown], color)


def _shaded_colors(depth, scale, ray_x, ray_y):
    """Return one color with light and shadow, so that the shape can be seen."""
    z = smooth_depth(depth) * np.float32(scale * 1000.0)
    surface = np.dstack([ray_x * z, ray_y * z, z]).astype(np.float32)
    across, down = np.zeros_like(surface), np.zeros_like(surface)
    across[:, 1:-1] = surface[:, 2:] - surface[:, :-2]
    down[1:-1] = surface[2:] - surface[:-2]
    # The cross product of both directions is perpendicular to the surface.
    normal = np.stack(
        [
            across[:, :, 2] * down[:, :, 1] - across[:, :, 1] * down[:, :, 2],
            across[:, :, 0] * down[:, :, 2] - across[:, :, 2] * down[:, :, 0],
            across[:, :, 1] * down[:, :, 0] - across[:, :, 0] * down[:, :, 1],
        ],
        axis=-1,
    )
    length = np.sqrt((normal * normal).sum(axis=2))
    light = LIGHT / np.linalg.norm(LIGHT)
    brightness = np.clip(normal @ light / np.maximum(length, 1e-6), 0, 1)
    brightness = 0.25 + 0.75 * brightness
    return (brightness[:, :, None] * np.float32(PLAIN_COLOR)).astype(np.uint8)


def _infrared_colors(gray):
    """Return infrared as gray colors, lightened because it is often very dark."""
    if gray.size:
        bright = max(float(np.percentile(gray, 98)), 1.0)
        gray = np.clip(gray * np.float32(230.0 / bright), 0, 255).astype(np.uint8)
    return np.repeat(gray[:, None], 3, axis=1)


def _image_colors(frame, ray_x, ray_y, depth_mm):
    """Return the color that the color camera sees at each point."""
    image = frame.get_rgb()
    height, width = image.shape[:2]
    x, y = frame.color_alignment.project(ray_x, ray_y, depth_mm / 1000.0)
    visible = (x > -0.5) & (x < width - 0.5) & (y > -0.5) & (y < height - 0.5)
    colors = np.full((len(ray_x), 3), NO_IMAGE_COLOR, np.uint8)
    columns = np.round(x[visible]).astype(np.intp)
    rows = np.round(y[visible]).astype(np.intp)
    colors[visible] = image[rows, columns]
    return colors
