"""Depth ranges, point clouds, and the positions of the 3D view."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from f200_studio import DepthView, Frame, Sequence, export_video
from f200_studio.contours import MAIN_COLOR, ContourPlanes, contour_segments
from f200_studio.ui.scenes import CLOUD_BACKGROUND, CloudScene, FlatScene
from f200_studio.xyz import pixel_rays

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"
SCALE = 0.000125  # Meters per unit.
INTRINSICS = {
    "width": 640, "height": 480, "ppx": 320.0, "ppy": 240.0, "fx": 480.0,
    "fy": 480.0, "model": 2, "coeffs": [0.0] * 5,
}


def depth_of(depth_mm):
    return np.round(np.asarray(depth_mm) / (SCALE * 1000)).astype(np.uint16)


def segments_of(depth_mm, *planes):
    return contour_segments(
        depth_of(depth_mm), SCALE, ContourPlanes(*planes), *pixel_rays(INTRINSICS)
    )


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
    ramp = np.tile(np.linspace(400, 500, 640), (480, 1))
    segments = segments_of(ramp, 25, 460)
    assert set(segments.plane_mm) == {410, 435, 460, 485}
    assert set(segments.plane_mm[segments.is_main]) == {460}
    assert segments.depth_mm[segments.is_main] == pytest.approx(460, abs=0.01)
    # Each line is where the ramp has that distance, with parts of a pixel.
    columns = segments.interpolate(np.indices(ramp.shape, np.float32)[1])
    expected = (segments.plane_mm - 400) / 100 * 639
    assert columns == pytest.approx(np.stack([expected] * 2, axis=1), abs=1)


def test_contours_do_not_pile_up_at_jumps():
    depth = np.full((480, 640), 800.0)
    depth[200:280, 300:380] = 400
    assert not len(segments_of(depth, 10, 500).is_main)


def test_contour_around_a_hill_is_closed():
    """Every end of a piece is shared with another piece."""
    y, x = np.mgrid[:480, :640]
    hill = 600 - 150 * np.exp(-((x - 320) ** 2 + (y - 240) ** 2) / 100**2)
    segments = segments_of(hill, 1000, 500)
    ends = np.sort(np.stack([segments.first, segments.second]), axis=0).reshape(2, -1)
    _, times = np.unique(ends, axis=1, return_counts=True)
    assert len(segments.is_main) > 100 and (times == 2).all()


def test_rotated_contours_show_heights_over_a_table():
    """A camera 600 mm over a table, looking 40 degrees below the horizontal."""
    down = np.radians(40)
    ray_x, ray_y = pixel_rays(INTRINSICS)
    fall = ray_y * np.cos(down) + np.sin(down)  # Of each ray, for every mm forward.
    box = np.zeros((480, 640))
    box[200:300, 250:400] = 60  # Its top is 60 mm over the table.
    depth = (600 - box) / np.maximum(fall, 0.1)
    depth[fall < 0.3] = 0

    planes = ContourPlanes(20, 510, tilt_deg=50, pivot_mm=0)
    segments = contour_segments(depth_of(depth), SCALE, planes, ray_x, ray_y)
    assert not len(segments.is_main)  # Table and top are between two lines.
    straight = segments_of(depth, 20, 500)
    assert len(straight.is_main) > 1000

    # A slope of 100 mm is crossed at the right heights.
    slope = np.linspace(0, 100, 640)[None]
    segments = contour_segments(
        depth_of((600 - slope) / np.maximum(fall, 0.3)), SCALE, planes, ray_x, ray_y
    )
    ends = [segments.interpolate(ray) * segments.depth_mm for ray in (ray_x, ray_y)]
    height = ends[1] * np.cos(down) + segments.depth_mm * np.sin(down)
    inside = (segments.interpolate(fall) > 0.35).all(axis=1)
    assert set(segments.plane_mm[inside]) == {510, 530, 550, 570, 590}
    assert height[inside] == pytest.approx(
        np.repeat(segments.plane_mm[inside, None], 2, axis=1), abs=0.5
    )


def test_turned_contours_follow_a_wall():
    ray_x, _ = pixel_rays(INTRINSICS)
    turn = np.radians(-30)
    wall = 700 / (ray_x * np.sin(turn) + np.cos(turn))
    assert len(segments_of(wall, 20, 690).is_main)
    # Around the point at 500 mm, the plane of the wall is at this position.
    position = 700 + 500 * (1 - np.cos(turn))
    assert not len(segments_of(wall, 1000, position - 5, 0, -30, 500).is_main)
    both = segments_of(wall + ray_x * 20, 1000, position, 0, -30, 500)
    assert len(both.is_main) and both.is_main.all()


def test_contours_are_located_in_the_camera_images():
    frame = scene_frame()
    y, x = np.mgrid[:480, :640]
    hill = 600 - 150 * np.exp(-((x - 320) ** 2 + (y - 240) ** 2) / 100**2)
    frame._images["depth_raw"] = depth_of(hill)
    view = DepthView(contour_step_mm=1000, contour_at_mm=500)  # A single circle.

    def outline(image):
        rows, columns = np.nonzero((image[:, :, 0] > 150) & (image[:, :, 1] < 50))
        return columns.min(), columns.max(), rows.min(), rows.max()

    radius = 100 * np.log(1.5) ** 0.5  # Where the hill is at 500 mm.
    left, right = 320 - radius, 320 + radius
    top, bottom = 240 - radius, 240 + radius
    assert outline(frame.draw_contours("ir", view)) == pytest.approx(
        (left, right, top, bottom), abs=1.5
    )
    # The color camera is 25 mm to the right and its focal length is 600.
    scale, move = 600 / 480, -600 * 25 / 500
    expected = (
        320 - radius * scale + move, 320 + radius * scale + move,
        240 - radius * scale, 240 + radius * scale,
    )
    assert outline(frame.draw_contours("rgb", view)) == pytest.approx(
        expected, abs=1.5
    )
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


def test_contours_in_3d_are_covered_by_near_objects():
    """Two hills, one behind the other when they are seen from the side."""
    y, x = np.mgrid[:480, :640]
    frame = scene_frame()
    frame._images["depth_raw"] = depth_of(
        700
        - 200 * np.exp(-((x - 200) ** 2 + (y - 240) ** 2) / 50**2)
        - 200 * np.exp(-((x - 440) ** 2 + (y - 240) ** 2) / 50**2)
    )
    view = DepthView(contours=True, contour_step_mm=1000, contour_at_mm=600)
    scene = CloudScene()
    scene.resize(800, 600)
    scene.set_cloud(frame.get_point_cloud("plain", view))
    assert scene.cloud.contours.ends[:, :, 2] == pytest.approx(600)

    def main_columns():
        image = scene.render().astype(int)
        return np.unique(np.nonzero(np.abs(image - MAIN_COLOR).sum(axis=2) < 120)[1])

    front = main_columns()
    assert np.diff(front).max() > 50  # Both circles, separated.
    scene.look_from("side")
    visible = len(scene.cloud.contours.ends)
    drawn = []
    import f200_studio.ui.scenes as scenes

    original = scenes.draw_segments
    scenes.draw_segments = lambda image, x, *rest: drawn.append(len(x))
    try:
        scene.render()
    finally:
        scenes.draw_segments = original
    assert 0 < drawn[0] < 0.6 * visible

    hidden = replace(view, mode="window", center_mm=520, width_mm=50, hide_outside=True)
    assert not len(frame.get_point_cloud("plain", hidden).contours.ends)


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
