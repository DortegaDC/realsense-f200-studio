"""Ways to show depth with colors: which distances are seen, and with what detail."""

from dataclasses import dataclass

import cv2
import numpy as np

AUTO, WINDOW, FIXED = "auto", "window", "fixed"
# Working range of the F200, used by the fixed scale.
FIXED_RANGE_MM = (200.0, 1200.0)
CONTOUR_STEPS_MM = (1, 2, 5, 10, 20, 50, 100, 200)
CONTOURS_PER_VIEW = 10

# The colors of ``colorize_depth``, from near (blue) to far (red).
PALETTE = cv2.applyColorMap(
    np.arange(256, dtype=np.uint8)[:, None], cv2.COLORMAP_JET
)[:, 0]


@dataclass(frozen=True)
class DepthRange:
    """Distances that receive colors, and separation of the contour lines."""

    near_mm: float
    far_mm: float
    contour_step_mm: float | None = None


@dataclass
class DepthView:
    """How depth is shown, in the depth image and in the point cloud.

    ``mode`` selects the distances that receive the colors:

    - ``"auto"``: all the distances of each image. The same distance can change
      color from one image to the next.
    - ``"window"``: only ``width_mm`` millimeters around ``center_mm``, to see small
      differences at that distance.
    - ``"fixed"``: always the working range of the camera, to compare images.

    Distances outside a window or the fixed range are gray, or disappear with
    ``hide_outside``. ``contours`` adds lines of equal distance, like a map.
    """

    mode: str = AUTO
    center_mm: float = 500.0
    width_mm: float = 100.0
    contours: bool = False
    hide_outside: bool = False

    def range_of(self, depth, depth_scale):
        """Return the ``DepthRange`` for a raw image, or None without any depth."""
        if self.mode == WINDOW:
            near = max(0.0, self.center_mm - self.width_mm / 2)
            far = self.center_mm + self.width_mm / 2
        elif self.mode == FIXED:
            near, far = FIXED_RANGE_MM
        else:
            # A quarter of the points is enough to know the range.
            sample = depth[::2, ::2]
            sample = sample[sample > 0]
            if not sample.size:
                return None
            limits = np.percentile(sample, (2, 98)) * depth_scale * 1000.0
            near, far = float(limits[0]), float(limits[1])
        return DepthRange(near, far, self._contour_step(far - near))

    def _contour_step(self, span_mm):
        if not self.contours:
            return None
        return next(
            (step for step in CONTOUR_STEPS_MM if step * CONTOURS_PER_VIEW >= span_mm),
            CONTOUR_STEPS_MM[-1],
        )

    def outside(self, depth, depth_scale):
        """Return which points are outside the range, or None in automatic mode."""
        if self.mode == AUTO:
            return None
        limits = self.range_of(depth, depth_scale)
        units_per_mm = 1.0 / (depth_scale * 1000.0)
        return (depth < limits.near_mm * units_per_mm) | (
            depth > limits.far_mm * units_per_mm
        )

    def colorize(self, depth, depth_scale, contours=True):
        """Return raw uint16 depth as a BGR image; points without depth are black."""
        limits = self.range_of(depth, depth_scale)
        if limits is None:
            return np.zeros((*depth.shape, 3), np.uint8)
        image = self._color_table(limits, depth_scale)[depth]
        if contours and limits.contour_step_mm is not None:
            lines = contour_lines(depth, depth_scale, limits.contour_step_mm)
            image[lines] //= 4
        return image

    def _color_table(self, limits, depth_scale):
        """Return the color of each of the 65536 possible depth values.

        Looking colors up is faster than calculating them for every pixel.
        """
        distance = np.arange(65536, dtype=np.float32) * (depth_scale * 1000.0)
        span = max(limits.far_mm - limits.near_mm, 1e-6)
        position = np.clip((distance - limits.near_mm) * (255.0 / span), 0, 255)
        table = PALETTE[position.astype(np.uint8)]
        if self.mode != AUTO:
            outside = (distance < limits.near_mm) | (distance > limits.far_mm)
            if self.hide_outside:
                table[outside] = 0
            else:
                # Near is lighter, so the shapes can still be recognized.
                gray = np.interp(distance[outside], FIXED_RANGE_MM, (110, 45))
                table[outside] = gray.astype(np.uint8)[:, None]
        table[0] = 0
        return table


def smooth_depth(depth):
    """Return depth as float32 with less noise; points without depth do not count."""
    valid = (depth > 0).astype(np.float32)
    total = cv2.GaussianBlur(depth.astype(np.float32), (0, 0), 1.5)
    weight = cv2.GaussianBlur(valid, (0, 0), 1.5)
    return np.where(depth > 0, total / np.maximum(weight, 1e-6), 0)


def contour_lines(depth, depth_scale, step_mm):
    """Return the pixels where the distance passes a multiple of ``step_mm``."""
    level = (smooth_depth(depth) * (depth_scale * 1000.0 / step_mm)).astype(np.int32)
    valid = depth > 0
    lines = np.zeros(depth.shape, bool)
    lines[:, :-1] = (level[:, :-1] != level[:, 1:]) & valid[:, :-1] & valid[:, 1:]
    lines[:-1] |= (level[:-1] != level[1:]) & valid[:-1] & valid[1:]
    return lines
