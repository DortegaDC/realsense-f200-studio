"""Display the RGB, IR, depth, and XYZ images from one saved Shot folder."""

import argparse
from pathlib import Path

import cv2

from f200_studio import Frame


DEFAULT_SHOT = Path(__file__).resolve().parent / "data" / "shots" / "synthetic-motion-shot"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "shot",
        nargs="?",
        type=Path,
        default=DEFAULT_SHOT,
        help="Shot directory (defaults to the bundled synthetic sample).",
    )
    args = parser.parse_args()
    frame = Frame(args.shot)

    print("Shot:", args.shot)
    print("Size (width, height):", frame.size)
    print(
        "Streams: RGB={}, IR={}, Depth={}, XYZ={}".format(
            frame.has_rgb, frame.has_ir, frame.has_depth, frame.has_xyz
        )
    )
    for title, image in (
        ("RGB", frame.get_rgb()),
        ("IR", frame.get_ir()),
        ("Depth", frame.get_depth()),
        ("XYZ / Lab", frame.get_xyz()),
    ):
        if image is not None:
            cv2.imshow(title, image)

    print("Press any key in an image window to close all windows.")
    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
