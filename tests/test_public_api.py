from pathlib import Path

import numpy as np

from f200_studio import Frame, Sequence


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_SHOT = ROOT / "examples" / "data" / "shots" / "synthetic-motion-shot"
SAMPLE_SEQUENCE = ROOT / "examples" / "data" / "sequences" / "synthetic-motion"


def test_synthetic_shot_exposes_images_and_raw_depth():
    frame = Frame(SAMPLE_SHOT)

    assert frame.size == (320, 240)
    assert frame.has_rgb and frame.has_ir and frame.has_depth and frame.has_xyz
    assert frame.get_rgb().shape == (240, 320, 3)
    assert frame.get_ir().shape == (240, 320)
    assert frame.get_xyz().shape == (240, 320, 3)

    depth = frame.get_depth_data()
    assert depth.dtype == np.uint16
    assert depth.shape == (240, 320)
    assert frame.depth_scale_m_per_unit == 0.001


def test_synthetic_sequence_supports_sequential_and_random_access():
    with Sequence(SAMPLE_SEQUENCE) as sequence:
        assert sequence.frame_count == 12
        assert sequence.size == (320, 240)
        assert sequence.fps == 12.0
        assert sequence.metadata["camera"].startswith("Synthetic demo")

        success, first_frame = sequence.read()
        assert success and first_frame.index == 0
        assert first_frame.get_rgb().shape == (240, 320, 3)
        assert first_frame.get_depth_data().dtype == np.uint16

        frame_5 = sequence.get_frame(5)
        assert frame_5 is not None and frame_5.index == 5
        assert sequence.get_frame(sequence.frame_count) is None

        assert sequence.seek(sequence.frame_count)
        assert sequence.read() == (False, None)
        assert sequence.seek(0)
        assert len(list(sequence)) == sequence.frame_count

    assert not sequence.is_open
