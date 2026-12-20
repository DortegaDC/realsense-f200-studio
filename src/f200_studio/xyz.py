"""Utilities to deproject F200 depth and visualize XYZ in CIE Lab."""

from functools import lru_cache

import numpy as np


def serialize_intrinsics(intrinsics):
    """Convert pyrealsense intrinsics to JSON-serializable data."""
    return {
        "width": int(intrinsics.width),
        "height": int(intrinsics.height),
        "ppx": float(intrinsics.ppx),
        "ppy": float(intrinsics.ppy),
        "fx": float(intrinsics.fx),
        "fy": float(intrinsics.fy),
        "model": int(intrinsics.model),
        "coeffs": [float(value) for value in intrinsics.coeffs],
    }


def validate_intrinsics(intrinsics, models=(0, 2)):
    """Validate and normalize camera intrinsics loaded from JSON.

    ``models`` are the librealsense distortion models that can be used.
    """
    required = ("width", "height", "ppx", "ppy", "fx", "fy", "model", "coeffs")
    if not isinstance(intrinsics, dict) or not all(
        key in intrinsics for key in required
    ):
        raise ValueError("Camera calibration is missing required parameters.")

    try:
        width = int(intrinsics["width"])
        height = int(intrinsics["height"])
        ppx = float(intrinsics["ppx"])
        ppy = float(intrinsics["ppy"])
        fx = float(intrinsics["fx"])
        fy = float(intrinsics["fy"])
        model = int(intrinsics["model"])
        coeffs = [float(value) for value in intrinsics["coeffs"]]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Camera calibration contains non-numeric values.") from exc

    values = (ppx, ppy, fx, fy, *coeffs)
    if width <= 0 or height <= 0 or not all(np.isfinite(value) for value in values):
        raise ValueError("Camera calibration contains out-of-range values.")
    if fx <= 0 or fy <= 0 or model not in models or len(coeffs) != 5:
        raise ValueError("Camera calibration or distortion model is invalid.")
    return {
        "width": width,
        "height": height,
        "ppx": ppx,
        "ppy": ppy,
        "fx": fx,
        "fy": fy,
        "model": model,
        "coeffs": coeffs,
    }


@lru_cache(maxsize=4)
def _pixel_rays(width, height, ppx, ppy, fx, fy, model, coeffs):
    """Return X and Y at 1 m for every pixel; equal for all frames of a camera."""
    u, v = np.meshgrid(
        np.arange(width, dtype=np.float32),
        np.arange(height, dtype=np.float32),
    )
    x = (u - ppx) / fx
    y = (v - ppy) / fy

    # The F200 uses Inverse Brown-Conrady (model 2); match
    # librealsense's rs_deproject_pixel_to_point implementation.
    if model == 2:
        radius_squared = x * x + y * y
        factor = (
            1.0
            + coeffs[0] * radius_squared
            + coeffs[1] * radius_squared**2
            + coeffs[4] * radius_squared**3
        )
        x_undistorted = (
            x * factor
            + 2.0 * coeffs[2] * x * y
            + coeffs[3] * (radius_squared + 2.0 * x * x)
        )
        y_undistorted = (
            y * factor
            + 2.0 * coeffs[3] * x * y
            + coeffs[2] * (radius_squared + 2.0 * y * y)
        )
        x, y = x_undistorted, y_undistorted
    return x, y


def _calibration(intrinsics):
    """Return the intrinsics as the arguments of the cached functions."""
    keys = ("width", "height", "ppx", "ppy", "fx", "fy", "model")
    return (*(intrinsics[key] for key in keys), tuple(intrinsics["coeffs"]))


def pixel_rays(intrinsics):
    """Return X and Y of every pixel when its depth is 1."""
    return _pixel_rays(*_calibration(intrinsics))


def typical_intrinsics(width, height):
    """Return an approximate F200 calibration for files that do not include it."""
    focal = 475.0 * width / 640.0
    return {
        "width": width, "height": height, "ppx": width / 2, "ppy": height / 2,
        "fx": focal, "fy": focal, "model": 0, "coeffs": [0.0] * 5,
    }


def ray_lengths(intrinsics):
    """Return the distance to the camera of every pixel when its depth is 1."""
    return _ray_lengths(*_calibration(intrinsics))


@lru_cache(maxsize=4)
def _ray_lengths(*calibration):
    x, y = _pixel_rays(*calibration)
    return np.sqrt(x * x + y * y + 1.0)


def xyz_lab_image(depth, depth_scale_m_per_unit, intrinsics):
    """Return XYZ as CIE Lab colors using fixed ranges for the F200.

    X is encoded as Lab a (green-red), Y as b (blue-yellow), and Z as L
    (lightness). XYZ ranges use the calibrated field of view and the F200's
    nominal 0.2-1.0 m distance range.

    `intrinsics` is a dictionary from `serialize_intrinsics` or an equivalent
    structure with width, height, ppx, ppy, fx, fy, model, and coeffs.
    """
    import cv2

    depth = np.asarray(depth)
    if depth.ndim != 2 or depth.dtype != np.uint16:
        raise ValueError("Depth must be a single-channel uint16 image.")
    try:
        depth_scale_m_per_unit = float(depth_scale_m_per_unit)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Depth scale must be a positive number.") from exc
    if not np.isfinite(depth_scale_m_per_unit) or depth_scale_m_per_unit <= 0:
        raise ValueError("Depth scale must be a positive number.")

    intrinsics = validate_intrinsics(intrinsics)
    width = intrinsics["width"]
    height = intrinsics["height"]
    if depth.shape != (height, width):
        raise ValueError("Depth resolution does not match the camera calibration.")

    fx, fy = intrinsics["fx"], intrinsics["fy"]
    ppx, ppy = intrinsics["ppx"], intrinsics["ppy"]
    ray_x, ray_y = pixel_rays(intrinsics)

    z = depth.astype(np.float32) * float(depth_scale_m_per_unit)
    x = ray_x * z
    y = ray_y * z

    # Fixed spatial ranges ensure equal XYZ coordinates keep the same color
    # across frames and recordings.
    z_min_m, z_max_m = 0.2, 1.0
    x_max_m = z_max_m * max(abs(ppx / fx), abs((width - 1 - ppx) / fx))
    y_max_m = z_max_m * max(abs(ppy / fy), abs((height - 1 - ppy) / fy))

    lab = np.empty((height, width, 3), dtype=np.uint8)
    lab[:, :, 0] = np.clip((z - z_min_m) * (255.0 / (z_max_m - z_min_m)), 0, 255)
    lab[:, :, 1] = np.clip(x * (127.0 / x_max_m) + 128.0, 0, 255)
    lab[:, :, 2] = np.clip(y * (127.0 / y_max_m) + 128.0, 0, 255)
    image = cv2.cvtColor(lab, cv2.COLOR_Lab2BGR)
    image[depth == 0] = 0
    return image
