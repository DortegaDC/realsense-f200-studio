"""Play one stream from an F200 recording folder in an OpenCV window."""

import argparse
from pathlib import Path

import cv2

from f200_studio import Sequence



DEFAULT_SEQUENCE = (
    Path(__file__).resolve().parent / "data" / "sequences" / "synthetic-motion"
)

DEFAULT_SEQUENCE = Path("C:/Users/david.ortega.delcamp/Desktop/BORRAR/video")
STREAMS = {
    "RGB": "get_rgb",
    "IR": "get_ir",
    "Depth": "get_depth",
    "XYZ": "get_xyz",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sequence",
        nargs="?",
        type=Path,
        default=DEFAULT_SEQUENCE,
        help="Recording directory (defaults to the bundled synthetic sample).",
    )
    parser.add_argument(
        "--stream",
        choices=tuple(STREAMS),
        default="RGB",
        help="Image stream to display (default: RGB).",
    )
    args = parser.parse_args()

    with Sequence(args.sequence) as sequence:
        print(
            "Playing {} frames at {} fps; press q in the window to stop.".format(
                sequence.frame_count, sequence.fps
            )
        )
        delay_ms = max(1, round(1000 / sequence.fps))
        getter_name = STREAMS[args.stream]
        while True:
            success, frame = sequence.read()
            if not success:
                break
            image = getattr(frame, getter_name)()
            if image is None:
                raise RuntimeError(
                    "{} is unavailable in frame {}.".format(args.stream, frame.index)
                )
            cv2.imshow("F200 Studio - " + args.stream, image)
            if cv2.waitKey(delay_ms) & 0xFF == ord("q"):
                break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
