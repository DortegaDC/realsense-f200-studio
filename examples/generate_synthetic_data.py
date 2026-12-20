"""Generate small, deterministic sample recordings and shots without a camera."""

from pathlib import Path

import cv2
import numpy as np

from f200_studio.recording import RecordingWriter
from f200_studio.storage import SHOT_EXTENSION, VIDEO_EXTENSION, save_shot
from f200_studio.xyz import xyz_lab_image


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
WIDTH = 320
HEIGHT = 240
FPS = 12.0
CAMERA_NAME = "Synthetic demo data - not captured by a camera"
DEPTH_SCALE = 0.001
FRAME_COUNT = 12
INTRINSICS = {
    "width": WIDTH,
    "height": HEIGHT,
    "ppx": (WIDTH - 1) / 2,
    "ppy": (HEIGHT - 1) / 2,
    "fx": 280.0,
    "fy": 280.0,
    "model": 0,
    "coeffs": [0.0, 0.0, 0.0, 0.0, 0.0],
}


def make_frame(index, sequence):
    """Create aligned BGR, grayscale IR, and uint16 depth test images."""
    y, x = np.indices((HEIGHT, WIDTH), dtype=np.float32)
    phase = index / max(1, FRAME_COUNT - 1)

    rgb = np.empty((HEIGHT, WIDTH, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.clip(48 + x * 0.35 + 22 * np.sin(y / 23 + phase), 0, 255)
    rgb[:, :, 1] = np.clip(42 + y * 0.45 + 28 * np.cos(x / 31 - phase), 0, 255)
    rgb[:, :, 2] = np.clip(62 + (x + y) * 0.24, 0, 255)

    depth = np.full((HEIGHT, WIDTH), 860, dtype=np.uint16)
    depth += (x * 0.18 + y * 0.08).astype(np.uint16)
    if sequence == "motion":
        center_x = int(55 + phase * (WIDTH - 110))
        center_y = int(HEIGHT * 0.50 + 25 * np.sin(phase * np.pi * 2))
        radius = 30
        circle_depth = 540 + index * 6
        background_color = (30, 80, 220)
        foreground_color = (220, 180, 32)
        cv2.circle(depth, (center_x, center_y), radius, int(circle_depth), -1)
        cv2.circle(rgb, (center_x, center_y), radius, foreground_color, -1)
        cv2.circle(rgb, (center_x, center_y), radius, background_color, 2)
    else:
        center_x = WIDTH // 2
        center_y = HEIGHT // 2
        rectangle_depth = 620 + index * 5
        cv2.rectangle(depth, (70, 55), (250, 185), int(rectangle_depth), -1)
        cv2.ellipse(depth, (center_x, center_y), (52, 38), 0, 0, 360, 470, -1)
        cv2.rectangle(rgb, (70, 55), (250, 185), (40, 190, 220), -1)
        cv2.ellipse(rgb, (center_x, center_y), (52, 38), 0, 0, 360, (180, 65, 225), -1)
        cv2.putText(
            rgb,
            "SYNTHETIC",
            (80, 215),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (245, 245, 245),
            2,
            cv2.LINE_AA,
        )

    pattern = (np.sin(x / 7.0) + np.cos(y / 9.0)) * 18 + 125
    infrared = np.clip(pattern, 0, 255).astype(np.uint8)
    ir_center = (center_x, center_y)
    cv2.circle(infrared, ir_center, 34, 215, 2)
    cv2.putText(
        infrared,
        "IR DEMO",
        (10, 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        250,
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        rgb,
        "SYNTHETIC",
        (10, 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    return rgb, infrared, depth


def write_sequence(path, variant):
    writer = RecordingWriter(
        path,
        (HEIGHT, WIDTH),
        FPS,
        DEPTH_SCALE,
        depth_intrinsics=INTRINSICS,
        camera_name=CAMERA_NAME,
    )
    completed = False
    try:
        for index in range(FRAME_COUNT):
            rgb, infrared, depth = make_frame(index, variant)
            writer.write(rgb, infrared, depth, elapsed_ms=index * 1000 / FPS)
        completed = True
    finally:
        writer.close(complete=completed)


def write_shot(path, index, variant):
    rgb, infrared, depth = make_frame(index, variant)
    images = {
        "rgb": rgb,
        "ir": infrared,
        "xyz": xyz_lab_image(depth, DEPTH_SCALE, INTRINSICS),
        "depth": depth,
    }
    metadata = {
        "camera": CAMERA_NAME,
        "width": WIDTH,
        "height": HEIGHT,
        "frame_index": index,
        "timestamp_ms": round(index * 1000 / FPS, 3),
        "depth_scale_m_per_unit": DEPTH_SCALE,
        "depth_intrinsics": INTRINSICS,
    }
    save_shot(path, images, metadata)


def main():
    DATA_DIR.mkdir(exist_ok=True)
    for variant, shot_index in (("motion", 6), ("depth", 5)):
        name = "synthetic-" + variant
        write_sequence(DATA_DIR / (name + VIDEO_EXTENSION), variant)
        write_shot(DATA_DIR / (name + SHOT_EXTENSION), shot_index, variant)
    print("Synthetic recordings and shots created under {}.".format(DATA_DIR))


if __name__ == "__main__":
    main()
