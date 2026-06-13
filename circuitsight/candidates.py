"""Uncertain observations and K-best candidate circuit enumeration."""
from __future__ import annotations

import heapq
from dataclasses import asdict, dataclass, field

import numpy as np

from .board import strip_of
from .circuit import Circuit, Component, Supply
from .graph import net_map, netlist_hash

E12 = [float(f"{m * 10 ** d:g}") for d in range(1, 6)
       for m in (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2)] + [1e6]
SUPPLY_SHORT_PRIOR = 0.1   # soft penalties: unusual circuits stay possible
SHORTED_PART_PRIOR = 0.2


@dataclass
class ObservedPart:
    """What the vision system believes about one part."""
    id: str
    kind: str
    holes: list[dict[str, float]]                     # per terminal: hole -> probability
    values: dict[float, float] = field(default_factory=dict)  # empty = not visible
    flip_prob: float = 0.0                            # P(anode/cathode are swapped)
    attrs: dict = field(default_factory=dict)         # color, pixel positions, ...


@dataclass
class Observation:
    parts: list[ObservedPart]
    # Possible wire mix-ups: {"prob": p, "a": [wire_id, end], "b": [wire_id, end]}
    # means that with probability p those two ends are attached to the other wire.
    swaps: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Observation":
        parts = []
        for p in data["parts"]:
            values = {float(k): v for k, v in p.get("values", {}).items()}
            parts.append(ObservedPart(p["id"], p["kind"], p["holes"], values,
                                      p.get("flip_prob", 0.0), p.get("attrs", {})))
        return cls(parts, data.get("swaps", []))

    @classmethod
    def certain(cls, circuit: Circuit) -> "Observation":
        return cls([ObservedPart(c.id, c.kind, [{h: 1.0} for h in c.pins],
                                 {c.value: 1.0} if c.value is not None else {}, 0.0, dict(c.attrs))
                    for c in circuit.components])


DEFAULT_K = 2000


class Candidates(list):
    """Hypotheses plus the share of observation probability they account for."""
    coverage: float = 1.0


@dataclass
class Hypothesis:
    circuit: Circuit
    prior: float
    cls: str  # equivalent netlists share a class


def _options(dist: dict, limit: int, floor: float = 1e-4) -> list[tuple[object, float]]:
    ranked = sorted(dist.items(), key=lambda kv: -kv[1])[:limit]
    kept = [(k, p) for k, p in ranked if p >= floor] or ranked[:1]
    total = sum(p for _, p in kept)
    return [(k, p / total) for k, p in kept]


def generate(obs: Observation, supply: Supply | None = None, k: int = DEFAULT_K,
             max_holes: int = 6) -> Candidates:
    """K most probable joint assignments of holes, values and polarity.

    Hard constraint: one lead per hole. Electrical oddities (supply short, part
    with both leads on one net) only lower the prior.
    """
    variables: list[list[tuple[object, float]]] = []
    layout = []  # (part index, field, terminal)
    for i, part in enumerate(obs.parts):
        for t in (0, 1):
            variables.append(_options(part.holes[t], max_holes))
            layout.append((i, "hole", t))
        if part.values:
            variables.append(_options(part.values, 5))
            layout.append((i, "value", 0))
        if part.flip_prob > 0:
            variables.append(_options({False: 1 - part.flip_prob, True: part.flip_prob}, 2))
            layout.append((i, "flip", 0))
    for n, swap in enumerate(obs.swaps):
        variables.append(_options({False: 1 - swap["prob"], True: swap["prob"]}, 2))
        layout.append((n, "swap", 0))
    if not variables:
        return Candidates()
    logs = [np.log([p for _, p in v]) for v in variables]
    start = tuple([0] * len(variables))
    heap = [(-sum(l[0] for l in logs), start, 0)]
    found: list[tuple[Circuit, float]] = []
    pops = 0
    rejected = 0.0
    while heap and len(found) < k and pops < k * 50:
        neg, index, last = heapq.heappop(heap)
        pops += 1
        circuit = _build(obs, supply, variables, layout, index)
        if circuit is not None:
            found.append((circuit, float(np.exp(-neg))))
        else:
            rejected += float(np.exp(-neg))
        # Incrementing only positions >= last visits every assignment exactly once.
        for pos in range(last, len(variables)):
            if index[pos] + 1 < len(variables[pos]):
                nxt = index[:pos] + (index[pos] + 1,) + index[pos + 1:]
                cost = neg + logs[pos][index[pos]] - logs[pos][index[pos] + 1]
                heapq.heappush(heap, (float(cost), nxt, pos))
    weights = np.array([p * _electrical_prior(c) for c, p in found])
    weights /= weights.sum()
    result = Candidates(Hypothesis(c, float(w), netlist_hash(c)) for (c, _), w in zip(found, weights))
    result.coverage = float(min(1.0, sum(p for _, p in found) / max(1.0 - rejected, 1e-12)))
    return result


def _build(obs, supply, variables, layout, index) -> Circuit | None:
    chosen = {key: variables[n][index[n]][0] for n, key in enumerate(layout)}
    holes = [chosen[(i, "hole", t)] for i in range(len(obs.parts)) for t in (0, 1)]
    if len(set(holes)) != len(holes):
        return None
    ends = {(p.id, t): holes[2 * i + t] for i, p in enumerate(obs.parts) for t in (0, 1)}
    joined = dict(ends)  # which hole each component pin is electrically attached to
    for n, swap in enumerate(obs.swaps):
        if chosen[(n, "swap", 0)]:
            a, b = tuple(swap["a"]), tuple(swap["b"])
            joined[a], joined[b] = joined[b], joined[a]
    parts = []
    for i, part in enumerate(obs.parts):
        pins = (joined[(part.id, 0)], joined[(part.id, 1)])
        if chosen.get((i, "flip", 0)):
            pins = pins[::-1]  # anode/cathode swapped relative to the photo
        # "leads" keeps the holes of the physical ends as numbered on the photo,
        # which is what a person touches with a probe.
        attrs = dict(part.attrs, leads=[ends[(part.id, 0)], ends[(part.id, 1)]])
        parts.append(Component(part.id, part.kind, pins, chosen.get((i, "value", 0)), attrs))
    return Circuit(parts, supply)


def _electrical_prior(circuit: Circuit) -> float:
    nets = net_map(circuit)
    factor = 1.0
    if circuit.supply and nets[strip_of(circuit.supply.plus)] == nets[strip_of(circuit.supply.minus)]:
        factor *= SUPPLY_SHORT_PRIOR
    for c in circuit.components:
        if c.kind != "wire" and nets[strip_of(c.pins[0])] == nets[strip_of(c.pins[1])]:
            factor *= SHORTED_PART_PRIOR
    return factor
