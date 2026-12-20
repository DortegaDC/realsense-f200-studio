from pathlib import Path

import numpy as np
import pytest

from f200_studio import Frame, Sequence
from f200_studio.camera import colorize_depth
from f200_studio.player import Player, frame_times


SAMPLE_VIDEO = (
    Path(__file__).resolve().parents[1] / "examples/data/synthetic-motion.f200video"
)
SAMPLE_SHOT = (
    Path(__file__).resolve().parents[1] / "examples/data/synthetic-motion.f200shot"
)


def test_playback_uses_capture_times():
    assert frame_times({0: 5.0, 1: 46.0, 2: 90.0}, 3, 30) == [
        5.0, 46.0, 90.0,
    ]


@pytest.mark.parametrize("timestamps", [{}, {0: 0.0, 2: 80.0}, {0: 9.0, 1: 5.0, 2: 12.0}])
def test_playback_falls_back_to_nominal_fps(timestamps):
    assert frame_times(timestamps, 3, 10) == [0.0, 100.0, 200.0]


def test_shot_depth_colors_match_live_preview():
    frame = Frame(SAMPLE_SHOT)

    assert np.array_equal(
        frame.get_depth(),
        colorize_depth(frame.get_depth_data(), frame.depth_scale_m_per_unit),
    )


class FakeScheduler:
    """Run scheduled steps on request instead of waiting for them."""

    def __init__(self):
        self.pending = {}

    def after(self, delay_ms, callback):
        identifier = len(self.pending)
        self.pending[identifier] = callback
        return identifier

    def after_cancel(self, identifier):
        del self.pending[identifier]

    def run_next(self):
        self.pending.pop(next(iter(self.pending)))()


def test_player_plays_steps_and_seeks():
    scheduler = FakeScheduler()
    shown, errors = [], []
    player = Player(
        Sequence(SAMPLE_VIDEO), scheduler, lambda frame: shown.append(frame.index),
        lambda: None, errors.append,
    )
    last = player.last_index

    player.play()
    assert shown == [0] and not player.paused
    scheduler.run_next()
    assert player.index >= 1

    player.seek(1.0)
    assert player.index == last and player.paused
    player.seek(0.0)
    player.end_seek()
    assert player.index == 0 and not player.paused  # It was playing before.

    player.step(-1)
    assert player.index == 0 and player.paused
    player.step(last + 5)
    assert player.index == last and player.position == 1.0
    player.play()
    assert shown[-1] == 0  # Playing at the end starts again.

    player.close()
    assert not scheduler.pending and not errors
