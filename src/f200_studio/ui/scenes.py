"""What the large view draws: a flat image, or a point cloud seen from any side.

A scene only calculates images and positions. ``ImageView`` puts them on the
screen and passes on the movements of the mouse. All positions are canvas pixels.
"""

import cv2
import numpy as np

from ..contours import draw_segments

CLOUD_BACKGROUND = (20, 14, 11)  # BGR
# Direction of view of the buttons, as (yaw, pitch) in degrees.
CLOUD_VIEWS = {"front": (0, 0), "side": (-90, 0), "top": (0, 90)}


class Scene:
    """Zoom and movement shared by every scene."""

    MIN_ZOOM = 1.0
    MAX_ZOOM = 5.0
    can_rotate = False

    def __init__(self):
        self.width = self.height = 1  # Size of the canvas.
        self.zoom = 1.0
        self.pan_x = self.pan_y = 0.0

    def resize(self, width, height):
        self.width, self.height = max(1, width), max(1, height)

    def reset(self):
        """Show everything again."""
        self.zoom = 1.0
        self.pan_x = self.pan_y = 0.0

    def move(self, dx, dy):
        self.pan_x += dx
        self.pan_y += dy

    def zoom_at(self, factor, x, y):
        """Change the zoom, keeping the point under the pointer in its place."""
        zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, self.zoom * factor))
        change = zoom / self.zoom
        x -= self.width / 2
        y -= self.height / 2
        self.pan_x = x - (x - self.pan_x) * change
        self.pan_y = y - (y - self.pan_y) * change
        self.zoom = zoom


class FlatScene(Scene):
    """One BGR or grayscale image fitted to the canvas."""

    def __init__(self):
        super().__init__()
        self.image = None

    @property
    def scale(self):
        """Screen pixels per image pixel."""
        height, width = self.image.shape[:2]
        return min(self.width / width, self.height / height) * self.zoom

    @property
    def _origin(self):
        """Where the top left corner of the image is."""
        height, width = self.image.shape[:2]
        return (
            (self.width - width * self.scale) / 2 + self.pan_x,
            (self.height - height * self.scale) / 2 + self.pan_y,
        )

    def render(self):
        """Return the visible part of the image at its size on the screen."""
        scale = self.scale
        height, width = self.image.shape[:2]
        scaled_width = max(1, round(width * scale))
        scaled_height = max(1, round(height * scale))
        # Only the visible part is enlarged, so zooming costs no more time.
        view_width = min(scaled_width, self.width)
        view_height = min(scaled_height, self.height)
        margin_x = (scaled_width - view_width) / 2
        margin_y = (scaled_height - view_height) / 2
        self.pan_x = max(-margin_x, min(margin_x, self.pan_x))
        self.pan_y = max(-margin_y, min(margin_y, self.pan_y))
        if not margin_x and not margin_y:
            method = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
            return cv2.resize(
                self.image, (view_width, view_height), interpolation=method
            )
        # Align the pixel centers, as cv2.resize does.
        offset = (scale - 1) / 2
        transform = np.float32([
            [scale, 0, offset - margin_x + self.pan_x],
            [0, scale, offset - margin_y + self.pan_y],
        ])
        return cv2.warpAffine(
            self.image, transform, (view_width, view_height),
            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
        )

    def pixel_at(self, x, y):
        """Return the image pixel at a position, or None outside the image."""
        left, top = self._origin
        column = int((x - left) // self.scale)
        row = int((y - top) // self.scale)
        height, width = self.image.shape[:2]
        if 0 <= column < width and 0 <= row < height:
            return column, row
        return None

    def position_of(self, column, row):
        """Return where the center of an image pixel is."""
        left, top = self._origin
        return left + (column + 0.5) * self.scale, top + (row + 0.5) * self.scale


class CloudScene(Scene):
    """A ``PointCloud`` that turns around its center, seen with perspective."""

    MIN_ZOOM = 0.2
    MAX_ZOOM = 20.0
    can_rotate = True
    DEGREES_PER_PIXEL = 0.35
    # The lines are on the surface: they must be clearly behind it to be covered.
    LINE_MARGIN = 0.02
    NEAREST_MM = 20.0  # Closer points are behind the point of view.

    def __init__(self):
        super().__init__()
        self.image = None  # Last picture that was drawn.
        self.cloud = None
        self.yaw = self.pitch = 0.0
        self._center = None  # Point around which the cloud turns.
        self._distance = 1.0  # From the point of view to the center.
        self._extent = 1.0  # Size of the cloud, seen from the front.
        self._owners = None  # Which point is drawn at each pixel.
        self._block = 1  # Screen pixels per drawn pixel.

    def set_cloud(self, cloud):
        self.cloud = cloud
        if self._center is None and len(cloud.points):
            self._fit()

    def reset(self):
        """Look from the camera again and adapt to the size of the cloud."""
        super().reset()
        self.yaw = self.pitch = 0.0
        self._center = None
        if self.cloud is not None:
            self.set_cloud(self.cloud)

    def look_from(self, name):
        """Look from one of ``CLOUD_VIEWS`` at the points that are shown now."""
        self.reset()
        self.yaw, self.pitch = CLOUD_VIEWS[name]

    def rotate(self, dx, dy):
        self.yaw = (self.yaw - dx * self.DEGREES_PER_PIXEL + 180) % 360 - 180
        pitch = self.pitch + dy * self.DEGREES_PER_PIXEL
        self.pitch = max(-90.0, min(90.0, pitch))

    def _fit(self):
        """Choose the center and the size; isolated points are ignored."""
        points = self.cloud.points[::7]
        low, high = np.percentile(points, (2, 98), axis=0)
        self._center = (low + high) / 2
        self._center[2] = np.median(points[:, 2])
        separation = points - self._center
        across, _, deep = np.percentile(np.abs(separation), 98, axis=0)
        # Far enough to keep the cloud in front when it turns.
        self._distance = float(max(self._center[2], 1.3 * max(across, deep), 100.0))
        depth = np.maximum(separation[:, 2] + self._distance, self.NEAREST_MM)
        slope = np.percentile(np.abs(separation[:, :2]) / depth[:, None], 98, axis=0)
        self._extent = float(max(slope[0] * 0.75, slope[1], 0.001))

    # ----- Drawing -----

    @property
    def _focal(self):
        """Screen pixels per unit of slope."""
        size = min(self.width * 0.75, self.height)
        return 0.48 * size / self._extent * self.zoom

    @property
    def _rotation(self):
        yaw, pitch = np.radians([self.yaw, self.pitch])
        turn = np.array([
            [np.cos(yaw), 0, np.sin(yaw)], [0, 1, 0], [-np.sin(yaw), 0, np.cos(yaw)],
        ])
        tilt = np.array([
            [1, 0, 0],
            [0, np.cos(pitch), -np.sin(pitch)],
            [0, np.sin(pitch), np.cos(pitch)],
        ])
        return tilt @ turn

    def _project(self, points):
        """Return X, Y, and depth on the screen of N x 3 points."""
        rotation = self._rotation
        offset = np.array([0, 0, self._distance]) - rotation @ self._center
        seen = points @ rotation.T.astype(np.float32) + offset.astype(np.float32)
        depth = seen[:, 2]
        scale = self._focal / np.maximum(depth, self.NEAREST_MM)
        return (
            seen[:, 0] * scale + self.width / 2 + self.pan_x,
            seen[:, 1] * scale + self.height / 2 + self.pan_y,
            depth,
        )

    def _choose_point_size(self):
        """Return the size of each point so that surfaces look almost closed."""
        spacing = self._focal * self.cloud.step / 475.0 * 1.15
        # A reduced cloud is moving: draw it faster, with larger pixels.
        largest = 4 if self.cloud.step == 1 else 2
        self._block = int(np.clip(np.ceil(spacing / largest), 1, 4))
        return int(np.clip(np.ceil(spacing / self._block), 1, largest))

    def render(self):
        """Draw every point as a small square; near points cover far ones."""
        size = self._choose_point_size() if len(self.cloud.points) else 1
        width = -(-self.width // self._block)
        height = -(-self.height // self._block)
        owners = np.full(width * height, -1, np.int32)
        if len(self.cloud.points):
            x, y, depth = self._project(self.cloud.points)
            half = size / 2
            column = np.floor(x / self._block - half + 0.5)
            row = np.floor(y / self._block - half + 0.5)
            visible = np.flatnonzero(
                (depth > self.NEAREST_MM)
                & (column >= 0) & (column <= width - size)
                & (row >= 0) & (row <= height - size)
            )
            # From far to near: the last point written at a pixel is the one seen.
            # Sorting 16-bit numbers is several times faster.
            order = np.clip(65535 - depth[visible] * 8, 0, 65535).astype(np.uint16)
            visible = visible[np.argsort(order, kind="stable")].astype(np.int32)
            first = row[visible].astype(np.int32) * width
            first += column[visible].astype(np.int32)
            offsets = (np.arange(size)[:, None] * width + np.arange(size)).ravel()
            places = first[:, None] + offsets.astype(np.int32)
            owners[places.ravel()] = np.repeat(visible, size * size)
            distances = depth
        else:
            distances = np.empty(0, np.float32)
        self._owners = owners.reshape(height, width)

        # Owner -1 is the extra color at the end: the background.
        colors = np.empty((len(self.cloud.colors) + 1, 4), np.uint8)
        colors[:-1, :3] = self.cloud.colors
        colors[-1, :3] = CLOUD_BACKGROUND
        packed = colors.view(np.uint32)[:, 0][self._owners]
        picture = packed.view(np.uint8).reshape(height, width, 4)[:, :, :3]
        if self._block > 1:
            picture = cv2.resize(
                picture, None, fx=self._block, fy=self._block,
                interpolation=cv2.INTER_NEAREST,
            )[: self.height, : self.width]
        self.image = np.ascontiguousarray(picture)
        if self.cloud.contours is not None:
            self._draw_contours(self.cloud.contours, distances)
        return self.image

    def _draw_contours(self, contours, distances):
        """Draw the lines, except where a nearer surface covers them.

        ``distances`` contains the distance of every point to the point of view.
        """
        x, y, depth = (
            values.reshape(-1, 2) for values in self._project(contours.ends.reshape(-1, 3))
        )
        height, width = self._owners.shape
        column = np.floor(x.mean(axis=1) / self._block)
        row = np.floor(y.mean(axis=1) / self._block)
        visible = np.flatnonzero(
            (depth > self.NEAREST_MM).all(axis=1)
            & (column >= 0) & (column < width) & (row >= 0) & (row < height)
        )
        owner = self._owners[
            row[visible].astype(np.intp), column[visible].astype(np.intp)
        ]
        # Owner -1 is the background, which covers nothing.
        surface = np.append(distances, np.float32(np.inf))[owner]
        visible = visible[
            depth[visible].mean(axis=1) * (1 - self.LINE_MARGIN) <= surface
        ]
        draw_segments(
            self.image, x[visible], y[visible], contours.is_main[visible],
            contours.color,
        )

    def axes(self):
        """Return the direction on the screen of the X, Y, and Z axes."""
        return self._rotation[:2].T

    # ----- Positions -----

    def pixel_at(self, x, y):
        """Return the depth pixel of the point drawn at or beside a position."""
        if self._owners is None:
            return None
        column, row = int(x // self._block), int(y // self._block)
        radius = 3
        top, left = max(0, row - radius), max(0, column - radius)
        area = self._owners[top : row + radius + 1, left : column + radius + 1]
        rows, columns = np.nonzero(area >= 0)
        if not rows.size:
            return None
        nearest = np.argmin((rows + top - row) ** 2 + (columns + left - column) ** 2)
        pixel = self.cloud.pixels[area[rows[nearest], columns[nearest]]]
        return int(pixel % self.cloud.width), int(pixel // self.cloud.width)

    def position_of(self, column, row):
        """Return where the point of a depth pixel is, or None if not drawn."""
        pixels, step = self.cloud.pixels, self.cloud.step
        pixel = row // step * step * self.cloud.width + column // step * step
        index = int(np.searchsorted(pixels, pixel))
        if index >= len(pixels) or pixels[index] != pixel:
            return None
        x, y, depth = self._project(self.cloud.points[index : index + 1])
        if depth[0] <= self.NEAREST_MM:
            return None
        return float(x[0]), float(y[0])
