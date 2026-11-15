import cv2
import numpy as np

from f200_studio.camera import colorize_depth


def test_depth_preview_stretches_valid_range_and_keeps_invalid_pixels_black():
    depth = np.array([[0, 500, 700, 900]], dtype=np.uint16)

    preview = colorize_depth(depth, depth_scale=0.001)
    expected_colors = cv2.applyColorMap(
        np.array([[0, 127, 255]], dtype=np.uint8),
        cv2.COLORMAP_JET,
    )[0]

    assert np.array_equal(preview[0, 0], np.zeros(3, dtype=np.uint8))
    assert np.array_equal(preview[0, 1:], expected_colors)


def test_depth_preview_returns_black_when_every_pixel_is_invalid():
    depth = np.zeros((2, 3), dtype=np.uint16)

    preview = colorize_depth(depth, depth_scale=0.001)

    assert preview.shape == (2, 3, 3)
    assert preview.dtype == np.uint8
    assert not np.any(preview)
