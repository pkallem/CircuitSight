"""Standard 830-point solderless breadboard: topology and geometry.

Coordinates are in hole pitches (2.54 mm). x is the column number (1..63),
y runs from the top power rails (0) to the bottom ones (17).
Assumption: each power rail is continuous along the whole board. Some boards
split rails in the middle; that is not modelled.
"""
from __future__ import annotations

import math
import re

COLUMNS = 63
ROW_Y = {"T+": 0, "T-": 1, "a": 3, "b": 4, "c": 5, "d": 6, "e": 7,
         "f": 10, "g": 11, "h": 12, "i": 13, "j": 14, "B+": 16, "B-": 17}
TOP_ROWS, BOTTOM_ROWS = "abcde", "fghij"
RAILS = ("T+", "T-", "B+", "B-")
RAIL_COLUMNS = tuple(c for c in range(3, 63) if (c - 2) % 6)  # 50 holes per rail
# Extent of the board body in pitch units (used for rectification).
X_MIN, X_MAX, Y_MIN, Y_MAX = 0.0, 64.0, -1.5, 18.5

_HOLE = re.compile(r"^(T\+|T-|B\+|B-|[a-j])(\d{1,2})$")


class Board:
    def __init__(self) -> None:
        self.holes: dict[str, tuple[float, float]] = {}
        for row, y in ROW_Y.items():
            columns = RAIL_COLUMNS if row in RAILS else range(1, COLUMNS + 1)
            for col in columns:
                self.holes[f"{row}{col}"] = (float(col), float(y))

    def xy(self, hole: str) -> tuple[float, float]:
        return self.holes[hole]

    def nearest(self, x: float, y: float, k: int = 1) -> list[tuple[str, float]]:
        ranked = sorted((math.hypot(x - hx, y - hy), h) for h, (hx, hy) in self.holes.items())
        return [(h, d) for d, h in ranked[:k]]


def strip_of(hole: str) -> str:
    """The metal strip a hole belongs to, i.e. its connectivity with no wires."""
    match = _HOLE.match(hole)
    if not match:
        raise ValueError(f"not a breadboard hole: {hole!r}")
    row, col = match.group(1), int(match.group(2))
    if row in RAILS:
        if col not in RAIL_COLUMNS:
            raise ValueError(f"rail {row} has no hole at column {col}")
        return row
    if not 1 <= col <= COLUMNS:
        raise ValueError(f"column out of range: {hole!r}")
    return f"{'top' if row in TOP_ROWS else 'bot'}{col}"
