"""Relation between the pixels of the depth camera and those of the color camera.

The two cameras are a few centimeters apart, so the same object appears at
different pixels, and the difference depends on its distance.
"""

import cv2
import numpy as np

from .xyz import pixel_rays, serialize_intrinsics, validate_intrinsics

# How far from the selected color pixel a depth point can be, in pixels.
SEARCH_RADIUS = 4.0
# The search starts with one of every few depth pixels, to be fast enough to follow
# the mouse.
COARSE_STEP = 4
COARSE_RADIUS = 14.0


def serialize_alignment(color_intrinsics, extrinsics):
    """Convert the pyrealsense calibration to JSON-serializable data."""
    return {
        "intrinsics": serialize_intrinsics(color_intrinsics),
        "rotation": [float(value) for value in extrinsics.rotation],
        "translation": [float(value) for value in extrinsics.translation],
    }


class ColorAlignment:
    """Find depth points in the color image, and the opposite."""

    def __init__(self, data):
        """Read the data from ``serialize_alignment`` or raise a ValueError."""
        try:
            # librealsense stores the matrix by columns.
            self._rotation = np.array(data["rotation"], float).reshape(3, 3).T
            self._translation = np.array(data["translation"], float).reshape(3)
            intrinsics = data["intrinsics"]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("The color calibration is invalid.") from exc
        if not (
            np.isfinite(self._rotation).all() and np.isfinite(self._translation).all()
        ):
            raise ValueError("The color calibration is invalid.")
        self._intrinsics = validate_intrinsics(intrinsics, models=(0, 1))

    def project(self, ray_x, ray_y, depth_m):
        """Return the color pixel (x, y) of points given by direction and depth.

        This matches rs_transform_point_to_point and rs_project_point_to_pixel.
        """
        points = np.stack([ray_x * depth_m, ray_y * depth_m, depth_m], axis=-1)
        points = points @ self._rotation.T + self._translation
        x = points[..., 0] / points[..., 2]
        y = points[..., 1] / points[..., 2]
        camera = self._intrinsics
        if camera["model"] == 1:  # Modified Brown-Conrady distortion
            k1, k2, p1, p2, k3 = camera["coeffs"]
            squared = x * x + y * y
            factor = 1 + k1 * squared + k2 * squared**2 + k3 * squared**3
            x, y = x * factor, y * factor
            x, y = (
                x + 2 * p1 * x * y + p2 * (squared + 2 * x * x),
                y + 2 * p2 * x * y + p1 * (squared + 2 * y * y),
            )
        return x * camera["fx"] + camera["ppx"], y * camera["fy"] + camera["ppy"]

    def depth_mask_in_color(self, mask, depth, depth_scale, depth_intrinsics, size):
        """Return which color pixels show the depth pixels selected in ``mask``.

        ``size`` is the (height, width) of the color image.
        """
        rows, columns = np.nonzero(mask)
        ray_x, ray_y = pixel_rays(depth_intrinsics)
        x, y = self.project(
            ray_x[rows, columns], ray_y[rows, columns],
            depth[rows, columns] * float(depth_scale),
        )
        visible = (x > -0.5) & (x < size[1] - 0.5) & (y > -0.5) & (y < size[0] - 0.5)
        found = np.zeros(size, np.uint8)
        found[
            np.round(y[visible]).astype(np.intp), np.round(x[visible]).astype(np.intp)
        ] = 1
        # The color image has more detail: join the points that were separated.
        return cv2.morphologyEx(found, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0

    def color_position(self, x, y, depth_m, depth_intrinsics):
        """Return the color pixel of a depth pixel, or None outside the image."""
        ray_x, ray_y = pixel_rays(depth_intrinsics)
        color_x, color_y = self.project(ray_x[y, x], ray_y[y, x], depth_m)
        color_x, color_y = round(float(color_x)), round(float(color_y))
        if (
            0 <= color_x < self._intrinsics["width"]
            and 0 <= color_y < self._intrinsics["height"]
        ):
            return color_x, color_y
        return None

    def depth_position(self, color_x, color_y, depth, depth_scale, depth_intrinsics):
        """Return the depth pixel seen at a color pixel, or None without depth."""
        ray_x, ray_y = pixel_rays(depth_intrinsics)

        def locate(rows, columns):
            """Return the depth of some pixels and their distance to the color one."""
            depth_m = depth[rows, columns] * float(depth_scale)
            x, y = self.project(ray_x[rows, columns], ray_y[rows, columns], depth_m)
            return depth_m, (x - color_x) ** 2 + (y - color_y) ** 2

        rows, columns = np.nonzero(depth[::COARSE_STEP, ::COARSE_STEP])
        _, separation = locate(rows * COARSE_STEP, columns * COARSE_STEP)
        close = separation <= COARSE_RADIUS**2
        height, width = depth.shape
        area = np.zeros((-(-height // COARSE_STEP), -(-width // COARSE_STEP)), np.uint8)
        area[rows[close], columns[close]] = 1
        area = cv2.dilate(area, np.ones((3, 3), np.uint8))
        area = area.repeat(COARSE_STEP, axis=0).repeat(COARSE_STEP, axis=1)
        rows, columns = np.nonzero(area[:height, :width] * (depth > 0))
        if not rows.size:
            return None
        depth_m, separation = locate(rows, columns)
        close = np.nonzero(separation <= SEARCH_RADIUS**2)[0]
        if not close.size:
            return None
        # A near object can cover a far one: keep the points on the front
        # surface, and then the one closest to the selected pixel.
        front = close[depth_m[close] <= depth_m[close].min() * 1.03]
        best = front[np.argmin(separation[front])]
        return int(columns[best]), int(rows[best])
