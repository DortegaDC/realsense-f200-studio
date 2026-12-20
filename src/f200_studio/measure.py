"""Real distances calculated from raw depth.

A single depth point can be wrong, mostly at the edges of objects. Every
measurement is therefore the median of a small square of points.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from .xyz import ray_lengths

WINDOW = 5  # Side of the square, in pixels.
# The nearest and farthest points must be on a surface: squares with a larger
# difference than this contain an edge or noise.
MAX_SPREAD_MM = 30.0
# Keep the previous nearest or farthest point while it is this close to the new
# one. Otherwise, the mark would jump across any flat surface.
STEADY_MM = 5.0


@dataclass(frozen=True)
class Measurement:
    """Distance to one point of the image.

    ``distance_mm`` is the straight line from the camera to the point.
    ``depth_mm`` only counts the distance forward from the camera. Both are equal
    when the file does not include the calibration.
    """

    x: int
    y: int
    distance_mm: float
    depth_mm: float


def measure_point(depth, depth_scale, intrinsics, x, y):
    """Return the ``Measurement`` at a pixel, or None without valid depth."""
    height, width = depth.shape
    if not (0 <= x < width and 0 <= y < height):
        return None
    margin = WINDOW // 2
    square = depth[
        max(0, y - margin) : y + margin + 1, max(0, x - margin) : x + margin + 1
    ]
    valid = square[square > 0]
    if valid.size * 2 < square.size:
        return None
    depth_mm = float(np.median(valid)) * depth_scale * 1000.0
    ray = 1.0 if intrinsics is None else float(ray_lengths(intrinsics)[y, x])
    return Measurement(int(x), int(y), depth_mm * ray, depth_mm)


def measure_extremes(depth, depth_scale, intrinsics):
    """Return the nearest and farthest ``Measurement`` of an image.

    Both are None when no surface has valid depth.
    """
    square = np.ones((WINDOW, WINDOW), np.uint8)
    complete = cv2.erode((depth > 0).astype(np.uint8), square)
    spread = cv2.subtract(cv2.dilate(depth, square), cv2.erode(depth, square))
    surface = (complete > 0) & (spread * (depth_scale * 1000.0) <= MAX_SPREAD_MM)
    if not surface.any():
        return None, None
    distance = cv2.medianBlur(depth, WINDOW).astype(np.float32)
    if intrinsics is not None:
        distance *= ray_lengths(intrinsics)

    def measure(index):
        y, x = np.unravel_index(index, depth.shape)
        return measure_point(depth, depth_scale, intrinsics, int(x), int(y))

    return (
        measure(np.argmin(np.where(surface, distance, np.inf))),
        measure(np.argmax(np.where(surface, distance, -np.inf))),
    )


class DistanceTracker:
    """Follow the nearest, farthest, and chosen points from image to image."""

    def __init__(self):
        self.show_nearest = False
        self.show_farthest = False
        self.point = None  # Chosen (x, y), or None.
        self._previous = {}

    @property
    def active(self):
        return self.show_nearest or self.show_farthest or self.point is not None

    def measure(self, frame):
        """Return the requested measurements of a ``Frame`` by name.

        The names are "nearest", "farthest", and "point". A value is None when
        there is no valid depth.
        """
        found = {}
        if self.show_nearest or self.show_farthest:
            nearest, farthest = frame.measure_extremes()
            if self.show_nearest:
                found["nearest"] = self._steady(frame, "nearest", nearest)
            if self.show_farthest:
                found["farthest"] = self._steady(frame, "farthest", farthest)
        if self.point is not None:
            found["point"] = frame.measure(*self.point)
        self._previous = found
        return found

    def _steady(self, frame, name, new):
        previous = self._previous.get(name)
        if new is None or previous is None:
            return new
        same_place = frame.measure(previous.x, previous.y)
        if (
            same_place is not None
            and abs(same_place.distance_mm - new.distance_mm) <= STEADY_MM
        ):
            return same_place
        return new
