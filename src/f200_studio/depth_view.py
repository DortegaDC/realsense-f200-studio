"""Ways to show depth with colors: which distances are seen, and with what detail."""

from dataclasses import dataclass

import cv2
import numpy as np

from .contours import ContourPlanes

AUTO, WINDOW, FIXED = "auto", "window", "fixed"
# Working range of the F200, used by the fixed scale.
FIXED_RANGE_MM = (200.0, 1200.0)

# The colors of ``colorize_depth``, from near (blue) to far (red).
PALETTE = cv2.applyColorMap(
    np.arange(256, dtype=np.uint8)[:, None], cv2.COLORMAP_JET
)[:, 0]


@dataclass(frozen=True)
class DepthRange:
    """Distances that receive colors."""

    near_mm: float
    far_mm: float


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
    ``hide_outside``.

    ``contours`` adds lines of equal distance, like a map, in any mode. The main one,
    in another color, is at ``contour_at_mm``, and there is another one every
    ``contour_step_mm`` before and after it. ``contour_tilt_deg`` and
    ``contour_turn_deg`` change the direction in which those distances are measured:
    for example, to get heights over a table that is seen obliquely. They rotate around
    the point in front of the camera at ``contour_pivot_mm``, which keeps its value.
    """

    mode: str = AUTO
    center_mm: float = 500.0
    width_mm: float = 100.0
    contours: bool = False
    contour_step_mm: float = 20.0
    contour_at_mm: float = 500.0
    contour_tilt_deg: float = 0.0
    contour_turn_deg: float = 0.0
    contour_pivot_mm: float = 500.0
    hide_outside: bool = False

    @property
    def contour_planes(self):
        """The ``ContourPlanes`` that these options describe."""
        return ContourPlanes(
            self.contour_step_mm, self.contour_at_mm, self.contour_tilt_deg,
            self.contour_turn_deg, self.contour_pivot_mm,
        )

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
        return DepthRange(near, far)

    @property
    def hides_outside(self):
        """Whether something disappears: in automatic mode nothing is outside."""
        return self.hide_outside and self.mode != AUTO

    def outside(self, depth, depth_scale):
        """Return which points are outside the range, or None in automatic mode."""
        if self.mode == AUTO:
            return None
        limits = self.range_of(depth, depth_scale)
        units_per_mm = 1.0 / (depth_scale * 1000.0)
        return (depth < limits.near_mm * units_per_mm) | (
            depth > limits.far_mm * units_per_mm
        )

    def colorize(self, depth, depth_scale):
        """Return raw uint16 depth as a BGR image, without the contour lines.

        Points without depth are black.
        """
        limits = self.range_of(depth, depth_scale)
        if limits is None:
            return np.zeros((*depth.shape, 3), np.uint8)
        return self._color_table(limits, depth_scale)[depth]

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
