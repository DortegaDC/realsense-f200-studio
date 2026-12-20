from pathlib import Path

import numpy as np
import pytest

from f200_studio import Frame
from f200_studio.measure import DistanceTracker

SCALE = 0.000125  # Meters per unit.
INTRINSICS = {
    "width": 640, "height": 480, "ppx": 320.0, "ppy": 240.0, "fx": 480.0,
    "fy": 480.0, "model": 2, "coeffs": [0.0] * 5,
}


def frame_with(depth_mm, intrinsics=INTRINSICS):
    depth = np.round(np.asarray(depth_mm) / (SCALE * 1000)).astype(np.uint16)
    images = dict.fromkeys(("rgb", "ir", "xyz", "depth_preview"))
    return Frame._from_images(
        {**images, "depth_raw": depth},
        {
            "width": 640, "height": 480, "depth_scale_m_per_unit": SCALE,
            "depth_intrinsics": intrinsics,
        },
    )


def wall(distance_mm=800.0):
    return np.full((480, 640), distance_mm)


def test_distance_is_the_straight_line_from_the_camera():
    frame = frame_with(wall(500))
    center = frame.measure(320, 240)
    assert center.distance_mm == pytest.approx(500, abs=0.2)

    # 240 pixels to the side with a focal length of 480 is a slope of 1/2.
    side = frame.measure(560, 240)
    assert side.depth_mm == pytest.approx(500, abs=0.2)
    assert side.distance_mm == pytest.approx(500 * 1.25**0.5, abs=0.2)

    plain = frame_with(wall(500), intrinsics=None).measure(560, 240)
    assert plain.distance_mm == plain.depth_mm


def test_points_without_depth_are_not_measured():
    depth = wall()
    depth[100:200, 100:200] = 0
    frame = frame_with(depth)
    assert frame.measure(150, 150) is None
    assert frame.measure(-1, 0) is None and frame.measure(640, 0) is None
    assert frame_with(wall(0)).measure_extremes() == (None, None)


def test_extremes_ignore_isolated_errors():
    depth = wall()
    depth[200:240, 300:340] = 350  # Near object
    depth[300:340, 400:440] = 1100  # Hole in the wall
    depth[50, 50] = 10  # Wrong points
    depth[60:62, 500] = 5000
    nearest, farthest = frame_with(depth).measure_extremes()
    assert 300 <= nearest.x < 340 and 200 <= nearest.y < 240
    assert nearest.depth_mm == pytest.approx(350, abs=0.2)
    assert 400 <= farthest.x < 440 and 300 <= farthest.y < 340
    assert farthest.depth_mm == pytest.approx(1100, abs=0.2)


def test_tracker_follows_movement_but_not_noise():
    tracker = DistanceTracker()
    assert not tracker.active
    tracker.show_nearest = True
    random = np.random.default_rng(0)

    def nearest(x):
        depth = wall() + random.normal(0, 1, (480, 640))
        depth[200:260, x : x + 60] -= 400
        return tracker.measure(frame_with(depth))["nearest"]

    first = nearest(300)
    again = [nearest(300) for _ in range(5)]
    assert {(point.x, point.y) for point in again} == {(first.x, first.y)}
    assert 100 <= nearest(100).x < 160

    tracker.show_nearest = False
    tracker.point = (10, 10)
    assert list(tracker.measure(frame_with(wall()))) == ["point"]


def test_saved_shots_can_be_measured():
    data = Path(__file__).resolve().parents[1] / "examples/data"
    frame = Frame(data / "synthetic-motion.f200shot")
    nearest, farthest = frame.measure_extremes()
    assert 0 < nearest.distance_mm < farthest.distance_mm


def aligned_frame(depth_mm):
    """Return a frame whose color camera is 25 mm to the right."""
    frame = frame_with(depth_mm)
    frame.metadata["color_alignment"] = {
        "intrinsics": {**INTRINSICS, "fx": 600.0, "fy": 600.0, "model": 1},
        "rotation": [1, 0, 0, 0, 1, 0, 0, 0, 1],
        "translation": [-0.025, 0, 0],
    }
    return frame


def test_points_are_located_in_the_color_image():
    frame = aligned_frame(wall(500))
    center = frame.measure(320, 240)
    assert frame.color_position(center) == (290, 240)  # 320 - 600 * 25 / 500
    found = frame.measure_color(290, 240)
    assert abs(found.x - 320) <= 1 and abs(found.y - 240) <= 1
    assert found.depth_mm == pytest.approx(500, abs=0.2)


def test_color_measurement_uses_the_front_object():
    depth = wall(900)
    depth[200:280, 280:360] = 400
    frame = aligned_frame(depth)
    position = frame.color_position(frame.measure(320, 240))
    assert frame.measure_color(*position).depth_mm == pytest.approx(400, abs=0.2)


def test_color_is_not_measured_without_its_calibration():
    frame = frame_with(wall(500))
    assert not frame.can_measure_color
    assert frame.measure_color(320, 240) is None
    frame.metadata["color_alignment"] = {"rotation": [1]}
    with pytest.raises(ValueError, match="calibration"):
        frame.can_measure_color
