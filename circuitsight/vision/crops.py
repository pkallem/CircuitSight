"""Axis-aligned crop of a two-lead part from the top view."""
import cv2
import numpy as np

CROP_W, CROP_H = 64, 32


def part_crop(rect: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Crop centred between terminals a and b (rectified pixels), a on the left.

    Scale follows the body size rule used by parts: it saturates for long spans.
    """
    mid = (np.asarray(a, float) + b) / 2
    axis = np.asarray(b, float) - a
    length = np.linalg.norm(axis) or 1.0
    u = axis / length
    n = np.array([-u[1], u[0]])
    span = float(np.clip(length * 0.7, 32, 48))  # rectified pixels shown horizontally
    step = span / CROP_W
    matrix = np.array([[u[0] * step, n[0] * step, 0], [u[1] * step, n[1] * step, 0]], np.float32)
    matrix[:, 2] = mid - matrix[:, :2] @ (CROP_W / 2, CROP_H / 2)
    return cv2.warpAffine(rect, matrix, (CROP_W, CROP_H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)
