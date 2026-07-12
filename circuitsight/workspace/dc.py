"""A small DC operating-point solver: sources, resistors and diodes (modified nodal analysis).

Enough for the current paths the bench computes, so it runs without ngspice (checked against it
in the tests).
"""
from __future__ import annotations

import math
import re

import numpy as np

VT, GMIN, SHUNT = 0.025852, 1e-12, 1e-9


class SolveError(RuntimeError):
    pass


def model(text: str) -> tuple[float, float, float]:
    """'D(IS=1e-18 N=1.9 RS=5)' -> (IS, N, RS)"""
    values = {k: float(v) for k, v in re.findall(r"(\w+)=([\d.eE+-]+)", text)}
    return values["IS"], values.get("N", 1.0), values.get("RS", 0.0)


def solve(sources: list, resistors: list, diodes: list) -> tuple[dict, list]:
    """sources (plus, minus, volts); resistors (key, a, b, ohms); diodes (key, anode, cathode, model).

    Returns ({key: amps from a to b}, [amps delivered by each source out of its plus node]).
    """
    resistors = list(resistors)
    junctions = []
    for key, a, b, text in diodes:
        saturation, emission, series = model(text)
        if series:
            resistors.append((None, a, f"{key}#j", series))
            a = f"{key}#j"
        junctions.append((key, a, b, saturation, emission * VT))
    nodes = sorted({n for s in sources for n in s[:2]} | {n for r in resistors for n in r[1:3]}
                   | {n for j in junctions for n in j[1:3]} - {"0"})
    index = {n: i for i, n in enumerate(n for n in nodes if n != "0")}
    size = len(index) + len(sources)
    if size == 0:
        return {}, []
    base, rhs = np.zeros((size, size)), np.zeros(size)

    def conduct(matrix, a, b, g):
        for x, y in ((a, b), (b, a)):
            if x in index:
                matrix[index[x], index[x]] += g
                if y in index:
                    matrix[index[x], index[y]] -= g

    for i in index.values():
        base[i, i] += SHUNT
    for _, a, b, ohms in resistors:
        conduct(base, a, b, 1.0 / ohms)
    for k, (plus, minus, volts) in enumerate(sources):
        row = len(index) + k
        for node, sign in ((plus, 1.0), (minus, -1.0)):
            if node in index:
                base[index[node], row] += sign
                base[row, index[node]] += sign
        rhs[row] = volts

    guess = [0.0] * len(junctions)
    x = np.zeros(size)
    volt = lambda x, n: x[index[n]] if n in index else 0.0
    for _ in range(300):
        matrix, vector = base.copy(), rhs.copy()
        for i, (_, a, b, saturation, nvt) in enumerate(junctions):
            current = saturation * math.expm1(guess[i] / nvt)
            g = saturation / nvt * math.exp(guess[i] / nvt) + GMIN
            conduct(matrix, a, b, g)
            offset = current + GMIN * guess[i] - g * guess[i]
            for node, sign in ((a, -1.0), (b, 1.0)):
                if node in index:
                    vector[index[node]] += sign * offset
        try:
            x = np.linalg.solve(matrix, vector)
        except np.linalg.LinAlgError as exc:
            raise SolveError("the supplies conflict, so there is no operating point") from exc
        change = 0.0
        for i, (_, a, b, saturation, nvt) in enumerate(junctions):
            new, old = volt(x, a) - volt(x, b), guess[i]
            critical = nvt * math.log(nvt / (math.sqrt(2) * saturation))
            if new > critical and abs(new - old) > 2 * nvt:  # keep the exponential from running away
                if old > 0:
                    step = 1 + (new - old) / nvt
                    new = old + nvt * math.log(step) if step > 0 else critical
                else:
                    new = nvt * math.log(new / nvt)
            change = max(change, abs(new - old))
            guess[i] = new
        if change < 1e-9:
            break
    else:
        raise SolveError("the simulation did not settle")

    currents = {key: (volt(x, a) - volt(x, b)) / ohms for key, a, b, ohms in resistors if key is not None}
    for i, (key, _, _, saturation, nvt) in enumerate(junctions):
        currents[key] = saturation * math.expm1(guess[i] / nvt)
    return currents, [-float(x[len(index) + k]) for k in range(len(sources))]
