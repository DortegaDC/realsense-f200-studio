"""Camera support helpers for the Intel RealSense F200."""

import os
import re
import sys
from pathlib import Path

_DLL_DIRECTORY_HANDLES = []


def colorize_depth(depth, depth_scale, max_distance_mm=None):
    """Colorize depth using its valid range, leaving raw values unchanged."""
    import cv2
    import numpy as np

    depth_mm = depth.astype(np.float32) * depth_scale * 1000.0
    valid = depth > 0
    if not np.any(valid):
        return np.zeros(depth.shape + (3,), dtype=np.uint8)

    if max_distance_mm is None:
        min_depth_mm, max_depth_mm = np.percentile(depth_mm[valid], (2, 98))
    else:
        min_depth_mm, max_depth_mm = 0.0, float(max_distance_mm)

    if max_depth_mm <= min_depth_mm:
        depth_8bit = np.full(depth.shape, 127, dtype=np.uint8)
    else:
        depth_8bit = np.clip(
            (depth_mm - min_depth_mm) * (255.0 / (max_depth_mm - min_depth_mm)),
            0,
            255,
        ).astype(np.uint8)
    colored = cv2.applyColorMap(depth_8bit, cv2.COLORMAP_JET)
    colored[~valid] = 0
    return colored


def configure_legacy_realsense():
    """Select the bundled camera files and adapt their parser for Windows.

    PYRS_INCLUDES and PYRS_LIBS can still point to another SDK build.
    """
    bundled_dir = Path(__file__).resolve().parent / "_camera"
    os.environ.setdefault("PYRS_INCLUDES", str(bundled_dir))
    os.environ.setdefault("PYRS_LIBS", str(bundled_dir))
    if str(bundled_dir) not in sys.path:
        sys.path.insert(0, str(bundled_dir))

    if sys.platform == "win32":
        import pycparser

        def parse_header(filename, use_cpp=False, cpp_path="cpp", cpp_args=None):
            # Keep pycparser's signature while bypassing unavailable cpp tools on Windows.
            _ = (use_cpp, cpp_path, cpp_args)
            text = Path(filename).read_text(encoding="latin")
            text = re.sub(r"/\*.*?\*/|//[^\r\n]*", "", text, flags=re.S)
            text = re.sub(r"(?m)^\s*#.*$", "", text)
            text = re.sub(r"(?m)^extern.*$", "", text)
            text = re.sub(r"(?m)^}\s*$", "", text)
            return pycparser.CParser().parse(text, filename=str(filename))

        pycparser.parse_file = parse_header

    library_path = os.environ["PYRS_LIBS"]
    if os.path.isdir(library_path):
        os.environ["PATH"] = library_path + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(library_path))
