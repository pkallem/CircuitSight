"""Predicted ohmmeter readings on the unpowered board.

Model and assumptions: supply disconnected; capacitors discharged and read as
open; LEDs and diodes read as open (a meter's ohms range usually stays below
their forward voltage - use the ohms range, not diode-test mode); closed
switches and wires are shorts; continuity beeps below BEEP_OHMS.
"""
from __future__ import annotations

import numpy as np

from .board import strip_of
from .circuit import Circuit
from .graph import net_map

BEEP_OHMS = 30.0
Point = tuple  # ("lead", part_id, terminal) or ("strip", strip_name)


def strip_for(circuit: Circuit, point: Point) -> str:
    if point[0] == "strip":
        return point[1]
    component = circuit.get(point[1])
    holes = component.attrs.get("leads") or component.pins
    return strip_of(holes[point[2]])


def resistance_matrix(circuit: Circuit, points: list[Point]) -> np.ndarray:
    """Effective resistance between every pair of probe points (inf = open)."""
    nets = net_map(circuit)
    names: dict[str, int] = {}

    def node(strip: str) -> int:
        net = nets.get(strip, strip)  # an untouched strip is its own net
        return names.setdefault(net, len(names))

    resistors = [(node(strip_of(c.pins[0])), node(strip_of(c.pins[1])), c.value or 1000.0)
                 for c in circuit.components if c.kind == "resistor"]
    index = np.array([node(strip_for(circuit, p)) for p in points])
    n = len(names)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    laplacian = np.zeros((n, n))
    for a, b, r in resistors:
        if a == b:
            continue
        parent[find(a)] = find(b)
        g = 1.0 / r
        laplacian[a, a] += g
        laplacian[b, b] += g
        laplacian[a, b] -= g
        laplacian[b, a] -= g
    result = np.full((n, n), np.inf)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        if len(members) == 1:
            result[members[0], members[0]] = 0.0
            continue
        sub = np.ix_(members, members)
        inverse = np.linalg.pinv(laplacian[sub])
        d = np.diag(inverse)
        result[sub] = np.maximum(d[:, None] + d[None, :] - 2 * inverse, 0.0)
        np.fill_diagonal(result, 0.0)
    return result[np.ix_(index, index)]
