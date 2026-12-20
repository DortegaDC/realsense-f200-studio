from pathlib import Path

import numpy as np
import pytest

from f200_studio import Frame
from f200_studio.camera import colorize_depth
from f200_studio.gui import F200App


SAMPLE_SHOT = (
    Path(__file__).resolve().parents[1] / "examples/data/synthetic-motion.f200shot"
)


def test_playback_uses_capture_times():
    assert F200App._playback_times({0: 5.0, 1: 46.0, 2: 90.0}, 3, 30) == [
        5.0, 46.0, 90.0,
    ]


@pytest.mark.parametrize("timestamps", [{}, {0: 0.0, 2: 80.0}, {0: 9.0, 1: 5.0, 2: 12.0}])
def test_playback_falls_back_to_nominal_fps(timestamps):
    assert F200App._playback_times(timestamps, 3, 10) == [0.0, 100.0, 200.0]


def test_shot_depth_colors_match_live_preview():
    frame = Frame(SAMPLE_SHOT)

    assert np.array_equal(
        frame.get_depth(),
        colorize_depth(frame.get_depth_data(), frame.depth_scale_m_per_unit),
    )
