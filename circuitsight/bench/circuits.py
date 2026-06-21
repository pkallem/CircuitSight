"""Random breadboard layouts for a set of circuit topologies."""
from __future__ import annotations

import numpy as np

from ..board import RAIL_COLUMNS, strip_of
from ..candidates import E12
from ..circuit import Circuit, Component, Supply

# (kind, node a, node b); "V"/"G" are the supply, LEDs point a -> b.
FAMILIAR = {
    "series_led": [("resistor", "V", "n1"), ("led", "n1", "G")],
    "divider": [("resistor", "V", "n1"), ("resistor", "n1", "G")],
    "rc": [("resistor", "V", "n1"), ("capacitor", "n1", "G")],
    "parallel_led": [("resistor", "V", "n1"), ("led", "n1", "G"),
                     ("resistor", "V", "n2"), ("led", "n2", "G")],
    "rc_led": [("resistor", "V", "n1"), ("capacitor", "n1", "G"),
               ("resistor", "n1", "n2"), ("led", "n2", "G")],
}
UNFAMILIAR = {
    "ladder": [("resistor", "V", "n1"), ("resistor", "n1", "G"),
               ("resistor", "n1", "n2"), ("resistor", "n2", "G")],
    "bridge": [("resistor", "V", "n1"), ("resistor", "V", "n2"), ("resistor", "n1", "G"),
               ("resistor", "n2", "G"), ("resistor", "n1", "n2")],
    "pi_filter": [("capacitor", "V", "G"), ("resistor", "V", "n1"), ("capacitor", "n1", "G"),
                  ("led", "n1", "n2"), ("resistor", "n2", "G")],
}
TOPOLOGIES = {**FAMILIAR, **UNFAMILIAR}
LED_COLORS = ("red", "green", "yellow", "blue")


def random_circuit(rng: np.random.Generator, names=tuple(FAMILIAR), attempts: int = 200) -> tuple[Circuit, str]:
    for _ in range(attempts):
        name = str(rng.choice(list(names)))
        circuit = _layout(rng, name, TOPOLOGIES[name])
        if circuit:
            return circuit, name
    raise RuntimeError("could not place a circuit")


def _layout(rng, name, topology) -> Circuit | None:
    internal = list(dict.fromkeys(n for _, a, b in topology for n in (a, b) if n not in "VG"))
    used: set[str] = set()
    column = int(rng.integers(4, 18))
    columns, sides = {}, {}
    side = "abcde" if rng.random() < 0.5 else "fghij"
    for node in ["V", *internal, "G"]:
        columns[node] = column
        sides[node] = side
        column += int(rng.integers(3, 8))
    if column > 63:
        return None
    rails = {"V": "T+" if side == "abcde" else "B+", "G": "T-" if side == "abcde" else "B-"}

    def free(node: str) -> str | None:
        options = [f"{r}{columns[node]}" for r in sides[node]]
        options = [h for h in options if h not in used]
        if not options:
            return None
        hole = str(rng.choice(options))
        used.add(hole)
        return hole

    def rail_hole(node: str) -> str | None:
        near = [c for c in RAIL_COLUMNS if abs(c - columns[node]) <= 4 and f"{rails[node]}{c}" not in used]
        if not near:
            return None
        hole = f"{rails[node]}{rng.choice(near)}"
        used.add(hole)
        return hole

    parts, counts = [], {}
    prefix = {"resistor": "R", "led": "D", "capacitor": "C", "wire": "W"}

    def add(kind, a, b, value=None, attrs=None):
        counts[kind] = counts.get(kind, 0) + 1
        parts.append(Component(f"{prefix[kind]}{counts[kind]}", kind, (a, b), value, attrs or {}))

    for node in ("V", "G"):  # jumpers from the rails into the terminal area
        a, b = rail_hole(node), free(node)
        if not a or not b:
            return None
        add("wire", a, b, attrs={"color": "red" if node == "V" else "black"})
    for kind, a, b in topology:
        pa, pb = free(a), free(b)
        if not pa or not pb:
            return None
        value, attrs = None, {}
        if kind == "resistor":
            value = float(rng.choice(E12[12:49]))  # 100 ohm .. 100 kohm
        elif kind == "capacitor":
            value = float(rng.choice([1e-8, 1e-7, 1e-6]))
        else:
            attrs = {"color": str(rng.choice(LED_COLORS))}
        add(kind, pa, pb, value, attrs)
    plus = next(f"{rails['V']}{c}" for c in RAIL_COLUMNS if f"{rails['V']}{c}" not in used)
    minus = next(f"{rails['G']}{c}" for c in RAIL_COLUMNS if f"{rails['G']}{c}" not in used)
    assert strip_of(plus) != strip_of(minus)
    return Circuit(parts, Supply(plus, minus, 5.0), name)
