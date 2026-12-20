"""Depth ranges, point clouds, and the positions of the 3D view."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from f200_studio import DepthView, Frame, Sequence, export_video
from f200_studio.depth_view import MAIN_CONTOUR_COLOR
from f200_studio.ui.scenes import CLOUD_BACKGROUND, CloudScene, FlatScene

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"
SCALE = 0.000125  # Meters per unit.
INTRINSICS = {
    "width": 640, "height": 480, "ppx": 320.0, "ppy": 240.0, "fx": 480.0,
    "fy": 480.0, "model": 2, "coeffs": [0.0] * 5,
}


def depth_of(depth_mm):
    return np.round(np.asarray(depth_mm) / (SCALE * 1000)).astype(np.uint16)


def scene_frame(intrinsics=INTRINSICS, aligned=True):
    """A wall at 800 mm with a box at 400 mm in front, and no depth on the left."""
    depth = np.full((480, 640), 800.0)
    depth[200:280, 300:380] = 400
    depth[:, :40] = 0
    rgb = np.zeros((480, 640, 3), np.uint8)
    rgb[:, :, 2] = 200  # Red
    metadata = {
        "width": 640, "height": 480, "depth_scale_m_per_unit": SCALE,
        "depth_intrinsics": intrinsics,
    }
    if aligned:
        metadata["color_alignment"] = {
            "intrinsics": {**INTRINSICS, "fx": 600.0, "fy": 600.0, "model": 1},
            "rotation": [1, 0, 0, 0, 1, 0, 0, 0, 1],
            "translation": [-0.025, 0, 0],
        }
    return Frame._from_images(
        {
            "rgb": rgb, "ir": np.full((480, 640), 50, np.uint8), "xyz": None,
            "depth_preview": None, "depth_raw": depth_of(depth),
        },
        metadata,
    )


# ----- Depth -----


def test_window_shows_small_differences():
    ramp = depth_of(np.tile(np.linspace(495, 505, 640), (480, 1)))
    ramp[0] = depth_of(900)
    ramp[1] = 0

    def colors(view):
        return len(np.unique(view.colorize(ramp, SCALE)[2:].reshape(-1, 3), axis=0))

    assert colors(DepthView("window", 500, 10)) > 10 * colors(DepthView("fixed"))
    image = DepthView("window", 500, 10).colorize(ramp, SCALE)
    assert len(set(image[0, 0])) == 1 and image[0, 0, 0] > 0  # Outside is gray.
    assert not image[1].any()
    hidden = DepthView("window", 500, 10, hide_outside=True).colorize(ramp, SCALE)
    assert not hidden[0].any() and hidden[2:].any(axis=2).all()


def test_fixed_scale_keeps_the_color_of_each_distance():
    view = DepthView("fixed")
    near = view.colorize(depth_of([[300, 500]]), SCALE)
    far = view.colorize(depth_of([[500, 1100]]), SCALE)
    assert (near[0, 1] == far[0, 0]).all()


def test_contours_have_their_own_position_and_separation():
    ramp = depth_of(np.tile(np.linspace(400, 500, 640), (480, 1)))

    def line_positions(view):
        """Return the distance of every line and of the main one."""
        plain = replace(view, contours=False).colorize(ramp, SCALE)
        image = view.colorize(ramp, SCALE)
        every = np.flatnonzero((image[240] != plain[240]).any(axis=1))
        main = np.flatnonzero((image[240] == MAIN_CONTOUR_COLOR).all(axis=1))
        return [np.linspace(400, 500, 640)[columns] for columns in (every, main)]

    for mode in ("auto", "window", "fixed"):  # The same lines with any colors.
        view = DepthView(
            mode, 450, 100, contours=True, contour_step_mm=25, contour_at_mm=460
        )
        every, main = line_positions(view)
        assert every == pytest.approx([410, 435, 460, 485], abs=0.5)
        assert main == pytest.approx([460], abs=0.5)


def test_contours_are_located_in_the_camera_images():
    frame = scene_frame()  # The box at 400 mm is in front of a wall at 800 mm.
    view = DepthView(contour_step_mm=1000, contour_at_mm=600)  # Only its outline.

    def outline(image):
        rows, columns = np.nonzero((image == MAIN_CONTOUR_COLOR).all(axis=2))
        return rows.min(), rows.max(), columns.min(), columns.max()

    assert outline(frame.draw_contours("ir", view)) == pytest.approx(
        (200, 280, 300, 380), abs=4
    )
    # In the color image, the box is larger and moves to the left.
    corners = [
        frame.color_position(frame.measure(*corner)) for corner in ((303, 203), (376, 276))
    ]
    top, bottom, left, right = outline(frame.draw_contours("rgb", view))
    assert (left, top) == pytest.approx(corners[0], abs=8)
    assert abs(bottom - corners[1][1]) <= 8 and right >= corners[1][0] - 8
    assert (frame.get_rgb()[:, :, 2] == 200).all()  # The original does not change.
    assert scene_frame(aligned=False).draw_contours("rgb", view) is None


def test_image_without_depth_is_black():
    empty = np.zeros((4, 4), np.uint16)
    for mode in ("auto", "window", "fixed"):
        view = DepthView(mode, contours=True)
        assert not view.colorize(empty, SCALE).any()


# ----- Point cloud -----


def test_points_are_real_millimeters():
    cloud = scene_frame().get_point_cloud()
    assert len(cloud.points) == 480 * 600 == len(cloud.colors)
    index = np.searchsorted(cloud.pixels, 100 * 640 + 560)
    # 240 and 140 pixels from the center, with a focal length of 480.
    assert cloud.points[index] == pytest.approx([400, -800 * 140 / 480, 800], abs=0.2)


def test_colorings():
    frame = scene_frame()
    assert frame.point_cloud_colorings == (
        "plain", "image", "infrared", "distance", "xyz"
    )
    for coloring in frame.point_cloud_colorings:
        cloud = frame.get_point_cloud(coloring, step=2)
        assert cloud.colors.shape == (240 * 300, 3)
    image = frame.get_point_cloud("image")
    center = np.searchsorted(image.pixels, 240 * 640 + 320)
    assert tuple(image.colors[center]) == (0, 0, 200)

    old = scene_frame(intrinsics=None, aligned=False)
    assert old.point_cloud_colorings == ("plain", "infrared", "distance")
    assert len(old.get_point_cloud("infrared").points)
    with pytest.raises(ValueError, match="3D"):
        old.get_point_cloud("image")


def test_window_cuts_the_cloud():
    view = DepthView("window", 400, 50, hide_outside=True)
    cloud = scene_frame().get_point_cloud("plain", view)
    assert len(cloud.points) == 80 * 80
    view.hide_outside = False
    assert len(scene_frame().get_point_cloud("plain", view).points) == 480 * 600


# ----- 3D view -----


@pytest.fixture
def cloud_scene():
    scene = CloudScene()
    scene.resize(800, 600)
    scene.set_cloud(scene_frame().get_point_cloud())
    return scene


def test_clicking_the_cloud_finds_its_depth_pixel(cloud_scene):
    for dx, dy, factor in ((0, 0, 1), (60, 25, 1), (-40, 30, 3), (0, 0, 8)):
        cloud_scene.rotate(dx, dy)
        cloud_scene.zoom_at(factor, 400, 300)
        assert cloud_scene.render().shape == (600, 800, 3)
        # The box is in front, so it is never covered.
        x, y = cloud_scene.position_of(340, 240)
        if 0 <= x < 800 and 0 <= y < 600:
            found = cloud_scene.pixel_at(x, y)
            assert abs(found[0] - 340) <= 2 and abs(found[1] - 240) <= 2


def test_near_points_cover_far_ones(cloud_scene):
    """Seen from the front, the box hides the wall; from the side, it stands out."""
    cloud_scene.render()
    x, y = cloud_scene.position_of(340, 240)
    assert abs(cloud_scene.pixel_at(x, y)[0] - 340) <= 2
    cloud_scene.look_from("side")
    cloud_scene.render()
    box, wall = (cloud_scene.position_of(*p)[0] for p in ((340, 240), (100, 240)))
    assert abs(box - wall) > 100


def test_wheel_keeps_the_point_under_the_pointer(cloud_scene):
    flat = FlatScene()
    flat.resize(800, 600)
    flat.image = np.zeros((480, 640, 3), np.uint8)
    for scene in (flat, cloud_scene):
        scene.render()
        x, y = scene.position_of(340, 240)
        scene.zoom_at(2.0, x, y)
        scene.render()
        assert scene.position_of(340, 240) == pytest.approx((x, y), abs=0.5)
        scene.reset()
        assert scene.zoom == 1.0


def test_side_view_centers_what_is_visible(cloud_scene):
    view = DepthView("window", 400, 50, hide_outside=True)
    cloud_scene.set_cloud(scene_frame().get_point_cloud("plain", view))
    cloud_scene.look_from("side")
    cloud_scene.render()
    assert cloud_scene.position_of(340, 240) == pytest.approx((400, 300), abs=15)


def test_empty_cloud_is_only_background():
    view = DepthView("window", 1500, 5, hide_outside=True)
    scene = CloudScene()
    scene.resize(80, 60)
    scene.set_cloud(scene_frame().get_point_cloud("plain", view))
    assert (scene.render() == CLOUD_BACKGROUND).all()
    assert scene.pixel_at(10, 10) is None and scene.position_of(340, 240) is None
    scene.reset()


def test_exported_depth_uses_the_selected_view(tmp_path):
    source = DATA / "synthetic-motion.f200video"
    view = DepthView("window", 1, 1, hide_outside=True)  # Nothing is that near.
    path = export_video(source, tmp_path / "depth.avi", "depth", depth_view=view)
    import cv2

    capture = cv2.VideoCapture(str(path))
    success, image = capture.read()
    capture.release()
    with Sequence(source) as recording:
        assert recording.get_frame(0).get_depth().any()
    assert success and image.max() < 10
