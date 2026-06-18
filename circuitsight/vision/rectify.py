"""Find the board in a photograph and warp it to a canonical top view."""
from __future__ import annotations

import cv2
import numpy as np

from ..board import X_MIN, Y_MIN
from .synth import BOARD, RECT_H, RECT_PX, RECT_W

CANONICAL = np.array([[0, 0], [RECT_W, 0], [RECT_W, RECT_H], [0, RECT_H]], np.float32)


class BoardNotFound(ValueError):
    pass


def _order(quad: np.ndarray) -> np.ndarray:
    """Clockwise from top-left, with a long edge first."""
    centre = quad.mean(axis=0)
    quad = quad[np.argsort(np.arctan2(*(quad - centre).T[::-1]))]
    quad = np.roll(quad, -int(np.argmin(quad.sum(axis=1))), axis=0)
    if np.linalg.norm(quad[1] - quad[0]) < np.linalg.norm(quad[3] - quad[0]):
        quad = np.roll(quad, -1, axis=0)
    return quad.astype(np.float32)


def find_corners(photo: np.ndarray) -> np.ndarray:
    """Corners of a light board on a darker background. Raises BoardNotFound."""
    gray = cv2.GaussianBlur(cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise BoardNotFound("no bright region found")
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    if cv2.contourArea(hull) < 0.08 * gray.size:
        raise BoardNotFound("no large board-like region; set the four corners manually")
    perimeter = cv2.arcLength(hull, True)
    for epsilon in (0.01, 0.02, 0.03, 0.05, 0.08):
        approx = cv2.approxPolyDP(hull, epsilon * perimeter, True)
        if len(approx) == 4:
            return _order(approx[:, 0].astype(np.float32))
    return _order(cv2.boxPoints(cv2.minAreaRect(hull)))


def _redness_order(rect: np.ndarray) -> float:
    """Positive when the red rail stripes sit above the blue ones."""
    hsv = cv2.cvtColor(rect, cv2.COLOR_BGR2HSV)
    hue, sat = hsv[..., 0].astype(int), hsv[..., 1]
    red = ((hue < 10) | (hue > 170)) & (sat > 90)
    blue = (hue > 95) & (hue < 130) & (sat > 90)
    # The stripes run almost the full width; wires rarely do.
    red_rows, blue_rows = (np.clip(m.mean(axis=1) - 0.4, 0, None) for m in (red, blue))
    if not red_rows.sum() or not blue_rows.sum():
        return 0.0
    y = np.arange(len(red_rows))
    score = 0.0
    for half in (slice(0, len(y) // 4), slice(-len(y) // 4, None)):
        r, b = red_rows[half], blue_rows[half]
        if r.sum() and b.sum():
            score += float((y[half] * b).sum() / b.sum() - (y[half] * r).sum() / r.sum())
    return score


def rectify(photo: np.ndarray, corners: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (top view, homography photo -> top view).

    Orientation comes from the rail stripes (red above blue). Pass corners
    (top-left first, clockwise) to override detection entirely.
    """
    manual = corners is not None
    quad = np.array(corners, np.float32) if manual else find_corners(photo)
    matrix = cv2.getPerspectiveTransform(quad, CANONICAL)
    rect = cv2.warpPerspective(photo, matrix, (RECT_W, RECT_H))
    if not manual and _redness_order(rect) < 0:
        matrix = cv2.getPerspectiveTransform(np.roll(quad, 2, axis=0), CANONICAL)
        rect = cv2.warpPerspective(photo, matrix, (RECT_W, RECT_H))
    return refine(photo, rect, matrix)


def refine(photo: np.ndarray, rect: np.ndarray, matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Re-fit the homography to the visible hole lattice."""
    gray = cv2.cvtColor(rect, cv2.COLOR_BGR2GRAY)
    dark = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 25)
    _, _, stats, centres = cv2.connectedComponentsWithStats(dark)
    keep = [(12 <= a <= 80 and w <= 10 and h <= 10) for _, _, w, h, a in stats[1:]]
    blobs = centres[1:][np.array(keep, bool)]
    expected = np.array([((x - X_MIN) * RECT_PX, (y - Y_MIN) * RECT_PX) for x, y in BOARD.holes.values()])
    if len(blobs) < 100:
        return rect, matrix
    distance = np.linalg.norm(blobs[:, None] - expected[None], axis=2)
    nearest = distance.argmin(axis=1)
    good = distance[np.arange(len(blobs)), nearest] < 0.4 * RECT_PX
    if good.sum() < 100:
        return rect, matrix
    correction, _ = cv2.findHomography(blobs[good].astype(np.float32),
                                       expected[nearest[good]].astype(np.float32), cv2.RANSAC, 2.0)
    if correction is None:
        return rect, matrix
    matrix = correction @ matrix
    return cv2.warpPerspective(photo, matrix, (RECT_W, RECT_H)), matrix
