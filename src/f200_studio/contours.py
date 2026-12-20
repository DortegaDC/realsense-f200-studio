"""Contour lines: where surfaces cross some parallel planes, like on a map.

The planes divide the space into layers of the same thickness, and the lines are the
limits between them. Where the depth jumps, such as at the edge of an object, no line is drawn,
because many would be piled up.
"""

from dataclasses import dataclass

import cv2
import numpy as np

# BGR colors. The depth palette does not contain the one of the main line.
MAIN_COLOR = (255, 0, 255)
DARK_COLOR = (20, 20, 20)
LIGHT_COLOR = (0, 220, 255)  # Visible over photographs.
# Neighboring points with a larger difference are not on the same surface.
JUMP_MM = 20.0
SMOOTHING_SIZE = 9  # Side of the square used to smooth, in pixels.
DRAWING_BITS = 4  # Fraction bits of the positions given to OpenCV.
# Tilted planes can be behind the camera. Nothing it measures is farther than this.
BEHIND_MM = 12000.0


@dataclass(frozen=True)
class ContourPlanes:
    """Parallel planes whose crossings with the surfaces are the contour lines.

    The main plane is at ``at_mm``, and there is another one every ``step_mm``. They
    face the camera unless they are tilted (around the horizontal axis) or turned
    (around the vertical one), in degrees. They rotate around the point in front of
    the camera at ``pivot_mm``.
    """

    step_mm: float
    at_mm: float
    tilt_deg: float = 0.0
    turn_deg: float = 0.0
    pivot_mm: float = 0.0

    @property
    def rotated(self):
        return self.tilt_deg != 0 or self.turn_deg != 0

    @property
    def direction(self):
        """Return the X, Y, and Z of the unit vector perpendicular to the planes."""
        tilt, turn = np.radians([self.tilt_deg, self.turn_deg])
        return (
            float(np.sin(turn) * np.cos(tilt)), float(np.sin(tilt)),
            float(np.cos(turn) * np.cos(tilt)),
        )

    def positions(self, depth_mm, ray_x, ray_y):
        """Return where every pixel is, in the direction perpendicular to the planes.

        Without rotation, it is the depth.
        """
        if not self.rotated:
            return depth_mm
        x, y, z = np.float32(self.direction)
        start = np.float32(self.pivot_mm * (1.0 - self.direction[2]))
        return depth_mm * (ray_x * x + ray_y * y + z) + start


def smooth_depth(depth):
    """Return depth as float32 with less noise; points without depth do not count."""
    valid = (depth > 0).astype(np.float32)
    square = (SMOOTHING_SIZE, SMOOTHING_SIZE)
    total = cv2.GaussianBlur(depth.astype(np.float32), square, 1.5)
    weight = cv2.GaussianBlur(valid, square, 1.5)
    return total / np.maximum(weight, np.float32(1e-6)) * valid


def _surfaces(depth, depth_scale):
    """Return as uint8 which pixels have depth and are not beside a jump."""
    square = np.ones((3, 3), np.uint8)
    nearest = cv2.erode(np.where(depth > 0, depth, np.uint16(65535)), square)
    farthest = cv2.dilate(depth, square)
    jump = cv2.subtract(farthest, nearest) > JUMP_MM / (depth_scale * 1000.0)
    # Smoothing mixes both sides of the jump in all this area.
    area = np.ones((SMOOTHING_SIZE, SMOOTHING_SIZE), np.uint8)
    return ((depth > 0) & (cv2.dilate(jump.view(np.uint8), area) == 0)).view(np.uint8)


def _layers(positions_mm, planes):
    """Return the position of every pixel in layers, and the layer of the main plane.

    The integer part is the number of the layer. It is never negative, because
    negative numbers would be rounded differently.
    """
    lowest = -BEHIND_MM if planes.rotated else 0.0
    main = int((planes.at_mm - lowest) // planes.step_mm) + 1
    start = planes.at_mm - main * planes.step_mm
    return (positions_mm - np.float32(start)) * np.float32(1.0 / planes.step_mm), main


@dataclass(frozen=True)
class ContourSegments:
    """Short straight pieces that form the lines, located between the pixels.

    Each end is between two neighboring pixels: ``first`` and ``second`` are the
    indexes of both in the flattened image, and ``fraction`` how far it is from the
    first to the second. ``depth_mm`` is the distance forward from the camera. These
    arrays have N x 2 values. ``plane_mm``, the position of the plane of each piece,
    and ``is_main`` have N.
    """

    first: np.ndarray
    second: np.ndarray
    fraction: np.ndarray
    depth_mm: np.ndarray
    plane_mm: np.ndarray
    is_main: np.ndarray

    def interpolate(self, values):
        """Return the value of a whole image at both ends of every piece."""
        return _interpolate(values, self.first, self.second, self.fraction)


def _interpolate(values, first, second, fraction):
    values = values.ravel()
    start = values[first]
    return start + (values[second] - start) * fraction


def contour_segments(depth, depth_scale, planes, ray_x, ray_y):
    """Return the ``ContourSegments`` of raw uint16 depth (marching squares).

    ``ray_x`` and ``ray_y`` are the X and Y of every pixel when its depth is 1.
    """
    depth_mm = smooth_depth(depth) * np.float32(depth_scale * 1000.0)
    position, main = _layers(planes.positions(depth_mm, ray_x, ray_y), planes)
    layer = np.clip(position, 0, 32767).astype(np.int16)
    # Each square has four neighboring pixels as corners, and is identified by the
    # first one. A line crosses it when they are in two consecutive layers.
    corners = np.ones((2, 2), np.uint8)
    high = cv2.dilate(layer, corners, anchor=(0, 0))
    low = cv2.erode(layer, corners, anchor=(0, 0))
    complete = cv2.erode(_surfaces(depth, depth_scale), corners, anchor=(0, 0))
    crossed = (high - low == 1) & (complete > 0)
    rows, columns = np.nonzero(crossed[:-1, :-1])
    limit = high[rows, columns].astype(np.int32)

    width = depth.shape[1]
    origin = rows * width + columns
    indexes = origin[:, None] + np.array([0, 1, width + 1, width])
    height = position.ravel()[indexes] - limit[:, None]
    beyond = height >= 0
    # The line enters and leaves through the sides whose ends are in both layers.
    crossed = beyond != np.roll(beyond, -1, axis=1)
    sides = np.stack(
        [crossed.argmax(axis=1), 3 - crossed[:, ::-1].argmax(axis=1)], axis=1
    )
    # With four crossed sides there are two lines: the other one uses sides 1 and 2.
    double = np.flatnonzero(crossed.all(axis=1))
    square = np.concatenate([np.arange(len(rows)), double])
    sides = np.concatenate([sides, np.tile([1, 2], (len(double), 1))])

    following = (sides + 1) % 4
    square = square[:, None]
    before, after = height[square, sides], height[square, following]
    limit = limit[square[:, 0]]
    first, second = indexes[square, sides], indexes[square, following]
    fraction = before / (before - after)
    return ContourSegments(
        first=first,
        second=second,
        fraction=fraction,
        depth_mm=_interpolate(depth_mm, first, second, fraction),
        plane_mm=planes.at_mm + (limit - main) * float(planes.step_mm),
        is_main=limit == main,
    )


def draw_segments(image, x, y, is_main, color):
    """Draw pieces over a BGR image, given the N x 2 X and Y of their ends."""
    height, width = image.shape[:2]
    margin = 50  # Pieces can be partly outside.
    near = (
        (x > -margin) & (x < width + margin) & (y > -margin) & (y < height + margin)
    ).all(axis=1)
    ends = np.round(np.stack([x, y], axis=-1) * (1 << DRAWING_BITS)).astype(np.int32)
    # The main line is drawn last, to be over the others.
    for chosen, line_color in (
        (near & ~is_main, color), (near & is_main, MAIN_COLOR),
    ):
        if chosen.any():
            cv2.polylines(
                image, list(ends[chosen]), False, line_color, 1, cv2.LINE_AA,
                DRAWING_BITS,
            )


def draw_contours(image, segments, color):
    """Draw the lines over an image with the same pixels as the depth."""
    rows, columns = np.indices(image.shape[:2], np.float32)
    draw_segments(
        image, segments.interpolate(columns), segments.interpolate(rows),
        segments.is_main, color,
    )
