"""Bayesian verification: choose measurements, update beliefs, track provenance."""
from __future__ import annotations

import copy
import itertools
import math
from dataclasses import dataclass

import networkx as nx
import numpy as np

from .board import strip_of
from .candidates import DEFAULT_K, Hypothesis, Observation, generate
from .circuit import Circuit, Supply
from .graph import net_map
from .measure import BEEP_OHMS, Point, resistance_matrix, strip_for

MODES = ("continuity", "resistance")
NOISE = 0.01          # probability that a reading is simply wrong
LOG_SIGMA = 0.03      # relative spread of a real resistance reading
# eig: information gain about the netlist class. ec2: equivalence-class edge
# cutting (Golovin, Krause & Ray 2010). eig_hypothesis: information gain about
# the exact candidate. split: most even split of posterior mass.
STRATEGIES = ("eig", "ec2", "eig_hypothesis", "split", "lowest_confidence", "random")


@dataclass(frozen=True)
class Probe:
    mode: str
    a: Point
    b: Point

    def to_dict(self) -> dict:
        return {"mode": self.mode, "a": list(self.a), "b": list(self.b)}

    @classmethod
    def from_dict(cls, d: dict) -> "Probe":
        return cls(d["mode"], tuple(d["a"]), tuple(d["b"]))


def _entropy(p: np.ndarray) -> float:
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


class Session:
    """Posterior over candidate circuits, updated one measurement at a time."""

    def __init__(self, obs: Observation, supply: Supply | None = None, k: int = DEFAULT_K,
                 hypotheses: list[Hypothesis] | None = None):
        self.obs, self.supply = obs, supply
        self.hyps = hypotheses or generate(obs, supply, k)
        if not self.hyps:
            raise ValueError("no candidate circuit satisfies the constraints")
        self.coverage = getattr(self.hyps, "coverage", 1.0)
        self.prior = np.array([h.prior for h in self.hyps])
        self.post = self.prior.copy()
        classes = sorted({h.cls for h in self.hyps})
        lookup = {c: i for i, c in enumerate(classes)}
        self.z = np.array([lookup[h.cls] for h in self.hyps])
        self.history: list[tuple[Probe, object]] = []
        self.inconsistent = False
        self.points = self._points()
        self.point_index = {p: i for i, p in enumerate(self.points)}
        self.R = np.stack([resistance_matrix(h.circuit, self.points) for h in self.hyps])
        self.pairs = self._pairs()
        self.probes, self.bins, self.nbins = self._outcome_table()

    # ---- probe space -------------------------------------------------
    def _points(self) -> list[Point]:
        leads = [("lead", p.id, t) for p in self.obs.parts for t in (0, 1)]
        strips = set()
        for h in self.hyps:
            strips.update(strip_of(x) for c in h.circuit.components for x in c.pins)
        if self.supply:
            strips.update([strip_of(self.supply.plus), strip_of(self.supply.minus)])
        return leads + [("strip", s) for s in sorted(strips)]

    def _pairs(self) -> list[tuple[int, int]]:
        kinds = {p.id: p.kind for p in self.obs.parts}
        pairs = []
        for i, j in itertools.combinations(range(len(self.points)), 2):
            a, b = self.points[i], self.points[j]
            # The two ends of one wire are trivially connected: nothing to learn.
            if (a[0] == b[0] == "lead" and a[1] == b[1] and kinds[a[1]] == "wire"
                    and a[1] not in self._swappable()):
                continue
            pairs.append((i, j))
        return pairs

    def _swappable(self) -> set[str]:
        return {end[0] for s in self.obs.swaps for end in (s["a"], s["b"])}

    def _outcome_table(self):
        """Discretise the predicted reading of every probe for every hypothesis."""
        ia, ib = np.array([p[0] for p in self.pairs]), np.array([p[1] for p in self.pairs])
        r = self.R[:, ia, ib].T  # probes x hypotheses
        continuity = (r < BEEP_OHMS).astype(np.int64)
        with np.errstate(divide="ignore"):
            logr = np.log(np.maximum(r, 1e-3))
        logr[r < BEEP_OHMS] = math.log(1e-3)
        order = np.argsort(logr, axis=1)
        ordered = np.take_along_axis(logr, order, axis=1)
        with np.errstate(invalid="ignore"):
            step = np.diff(ordered, axis=1) > 0.08  # inf - inf is nan -> same bin
        ids = np.concatenate([np.zeros((len(r), 1), np.int64), np.cumsum(step, axis=1)], axis=1)
        resistance = np.empty_like(ids)
        np.put_along_axis(resistance, order, ids, axis=1)
        probes = [Probe(m, self.points[i], self.points[j]) for m in MODES for i, j in self.pairs]
        bins = np.concatenate([continuity, resistance])
        nbins = np.concatenate([np.full(len(r), 2), ids[:, -1] + 1])
        return probes, bins, nbins

    # ---- beliefs -----------------------------------------------------
    def class_posterior(self) -> np.ndarray:
        return np.bincount(self.z, weights=self.post, minlength=self.z.max() + 1)

    def entropy(self) -> float:
        return _entropy(self.class_posterior())

    def map_hypothesis(self) -> Hypothesis:
        top = int(np.argmax(self.class_posterior()))
        members = np.flatnonzero(self.z == top)
        return self.hyps[members[np.argmax(self.post[members])]]

    def confidence(self) -> float:
        return float(self.class_posterior().max())

    def _joint(self, m: int, labels: np.ndarray, marginal: np.ndarray) -> np.ndarray:
        """P(label, reading) for probe m under the noise model."""
        n, nz = int(self.nbins[m]), len(marginal)
        joint = np.bincount(labels * n + self.bins[m], weights=self.post, minlength=nz * n).reshape(nz, n)
        wrong = NOISE / (n - 1)
        return joint * (1 - NOISE - wrong) + marginal[:, None] * wrong

    def information_gain(self, hypothesis_level: bool = False) -> np.ndarray:
        """Expected bits learned about the netlist class, for every probe."""
        if hypothesis_level:
            labels, pz = np.arange(len(self.hyps)), self.post
        else:
            labels, pz = self.z, self.class_posterior()
        gains = np.zeros(len(self.probes))
        for m, n in enumerate(self.nbins):
            if n < 2:
                continue
            joint = self._joint(m, labels, pz)
            conditional = joint / np.maximum(pz[:, None], 1e-300)
            logs = np.log2(np.where(conditional > 0, conditional, 1.0))
            gains[m] = _entropy(joint.sum(axis=0)) + float((joint * logs).sum())
        return gains

    def _edge_cut(self) -> np.ndarray:
        """EC2: expected posterior weight of between-class pairs removed."""
        pz = self.class_posterior()
        current = 1.0 - float((pz ** 2).sum())
        scores = np.zeros(len(self.probes))
        for m, n in enumerate(self.nbins):
            if n < 2:
                continue
            joint = self._joint(m, self.z, pz)
            py = joint.sum(axis=0)
            scores[m] = current - float((py * (py ** 2 - (joint ** 2).sum(axis=0))).sum())
        return scores

    def _split(self) -> np.ndarray:
        """Posterior mass outside the likeliest reading of each probe."""
        scores = np.zeros(len(self.probes))
        for m, (bins, n) in enumerate(zip(self.bins, self.nbins)):
            if n > 1:
                scores[m] = 1.0 - np.bincount(bins, weights=self.post, minlength=n).max()
        return scores

    def fresh(self) -> "Session":
        """Same candidates with no measurements; skips the expensive setup."""
        other = copy.copy(self)
        other.post, other.history, other.inconsistent = self.prior.copy(), [], False
        return other

    def next_probe(self, strategy: str = "eig", rng: np.random.Generator | None = None,
                   min_gain: float = 0.02) -> tuple[Probe, float] | None:
        gains = self.information_gain()
        done = {p for p, _ in self.history}
        usable = [m for m in np.flatnonzero(gains > min_gain) if self.probes[m] not in done]
        if not usable:
            return None
        if strategy == "eig":
            # Ties go to the earlier probe: continuity, and lead-to-lead first.
            best = max(usable, key=lambda m: (round(float(gains[m]), 6), -m))
        elif strategy in ("ec2", "eig_hypothesis", "split"):
            scores = (self._edge_cut() if strategy == "ec2" else
                      self._split() if strategy == "split" else self.information_gain(True))
            best = max(usable, key=lambda m: (round(float(scores[m]), 9), -m))
        elif strategy == "random":
            best = int((rng or np.random.default_rng()).choice(usable))
        elif strategy == "lowest_confidence":
            best = self._lowest_confidence(set(usable))
            if best is None:  # its own targets are exhausted
                best = max(usable, key=lambda m: gains[m])
        else:
            raise ValueError(f"unknown strategy {strategy!r}")
        return self.probes[best], float(gains[best])

    def _lowest_confidence(self, usable: set[int]) -> int | None:
        """Baseline: directly check whatever single item is least certain."""
        index = {p: m for m, p in enumerate(self.probes)}
        targets = []  # (confidence, [probe ids to try])
        for part in self.obs.parts:
            for t in (0, 1):
                lead = ("lead", part.id, t)
                mass: dict[str, float] = {}
                for h, w in zip(self.hyps, self.post):
                    s = strip_for(h.circuit, lead)
                    mass[s] = mass.get(s, 0.0) + float(w)
                ranked = sorted(mass, key=lambda s: -mass[s])
                ids = [index.get(Probe("continuity", lead, ("strip", s))) for s in ranked]
                targets.append((mass[ranked[0]], ids))
            if part.values:
                mass = {}
                for h, w in zip(self.hyps, self.post):
                    v = h.circuit.get(part.id).value
                    mass[v] = mass.get(v, 0.0) + float(w)
                ids = [index.get(Probe("resistance", ("lead", part.id, 0), ("lead", part.id, 1)))]
                targets.append((max(mass.values()), ids))
        for _, ids in sorted(targets, key=lambda t: t[0]):
            for m in ids:
                if m in usable:
                    return m
        return None

    def predicted(self, board: Circuit, probe: Probe, lead_holes: dict | None = None):
        """Noise-free reading of a probe on a board (True/False or ohms).

        lead_holes maps (part_id, terminal) as named in the observation to the
        hole that physical lead is really in. It is required whenever the board
        was not built from this session's own ids, e.g. detector output.
        """
        points = [probe.a, probe.b]
        if lead_holes is not None:
            points = [("strip", strip_of(lead_holes[(p[1], p[2])]) if (p[1], p[2]) in lead_holes
                       else f"nothing:{p[1]}:{p[2]}") if p[0] == "lead" else p for p in points]
        r = float(resistance_matrix(board, points)[0, 1])
        return r < BEEP_OHMS if probe.mode == "continuity" else r

    def record(self, probe: Probe, reading) -> None:
        """Bayes update. reading: bool (continuity) or ohms (None/inf = open)."""
        i, j = self.point_index[probe.a], self.point_index[probe.b]
        r = self.R[:, i, j]
        if probe.mode == "continuity":
            match = (r < BEEP_OHMS) == bool(reading)
            likelihood = np.where(match, 1 - NOISE, NOISE)
            explained = match
        else:
            value = math.inf if reading is None else float(reading)
            if math.isnan(value) or value < 0:
                raise ValueError("resistance must be zero or positive")
            if math.isinf(value):
                explained = np.isinf(r)
            elif value < BEEP_OHMS:
                explained = r < BEEP_OHMS
            else:
                with np.errstate(divide="ignore"):
                    error = np.abs(np.log(np.maximum(r, 1e-3)) - math.log(value))
                explained = error < 3 * LOG_SIGMA
            likelihood = np.where(explained, 1 - NOISE, NOISE)
        if self.post[explained].sum() < 1e-6:
            self.inconsistent = True  # no surviving candidate predicts this
        self.post = self.post * likelihood
        self.post /= self.post.sum()
        self.history.append((probe, reading))

    # ---- reporting ----------------------------------------------------
    def indistinguishable(self, threshold: float = 0.05) -> list[dict]:
        """Plausible netlists that no resistance or continuity test can separate."""
        pz = self.class_posterior()
        signatures: dict[bytes, list[int]] = {}
        for z in np.flatnonzero(pz > threshold):
            member = int(np.flatnonzero(self.z == z)[0])
            signatures.setdefault(self.bins[:, member].tobytes(), []).append(int(z))
        return [{"classes": len(v), "probability": float(pz[v].sum())}
                for v in signatures.values() if len(v) > 1]

    def _measured_graphs(self):
        connected, opened = nx.Graph(), []
        connected.add_nodes_from(self.points)
        for probe, reading in self.history:
            beeps = reading if probe.mode == "continuity" else (reading is not None and reading < BEEP_OHMS)
            if beeps:
                connected.add_edge(probe.a, probe.b)
            else:
                opened.append((probe.a, probe.b))
        return connected, opened

    def connections(self) -> list[dict]:
        """Terminal pairs with probability and provenance.

        verified      a chain of low-resistance readings links them (measured)
        verified_open a reading showed no direct path between them (measured)
        observed      both leads seen in one breadboard strip with high confidence
        inferred      probable from vision, topology and elimination, not probed
        unresolved    still ambiguous
        """
        best = self.map_hypothesis().circuit
        parts = [("lead", p.id, t) for p in self.obs.parts if p.kind != "wire" for t in (0, 1)]
        if self.supply:
            parts += [("strip", strip_of(self.supply.plus)), ("strip", strip_of(self.supply.minus))]
        nets = [net_map(h.circuit) for h in self.hyps]
        strips = [[strip_for(h.circuit, p) for p in parts] for h in self.hyps]
        connected, opened = self._measured_graphs()
        group = {n: i for i, comp in enumerate(nx.connected_components(connected)) for n in comp}
        open_groups = {frozenset((group[a], group[b])) for a, b in opened if a in group and b in group}
        visual = {("lead", p.id, t): max(p.holes[t].values()) for p in self.obs.parts for t in (0, 1)}
        best_strips = {p: strip_for(best, p) for p in parts}
        codes: dict[str, int] = {}
        table = np.array([[codes.setdefault(nets[h].get(s, s), len(codes)) for s in strips[h]]
                          for h in range(len(self.hyps))])
        rows = []
        for i, j in itertools.combinations(range(len(parts)), 2):
            a, b = parts[i], parts[j]
            p = float(self.post[table[:, i] == table[:, j]].sum())
            if group[a] == group[b]:
                status = "verified"
            elif frozenset((group[a], group[b])) in open_groups:
                status = "verified_open"
            elif p >= 0.9:
                direct = best_strips[a] == best_strips[b] and min(visual.get(a, 1), visual.get(b, 1)) >= 0.9
                status = "observed" if direct else "inferred"
            elif p > 0.1:
                status = "unresolved"
            else:
                continue
            rows.append({"a": list(a), "b": list(b), "probability": round(min(p, 1.0), 4), "status": status})
        return rows

    def summary(self) -> dict:
        return {"confidence": self.confidence(), "entropy_bits": self.entropy(),
                "candidates": len(self.hyps), "coverage": self.coverage, "netlist_classes": int(self.z.max() + 1),
                "measurements": len(self.history), "inconsistent": self.inconsistent,
                "indistinguishable": self.indistinguishable(),
                "circuit": self.map_hypothesis().circuit.to_dict()}


def run(session: Session, truth: Circuit, strategy: str, rng: np.random.Generator,
        target: float = 0.95, budget: int = 30, noise: float = NOISE,
        lead_holes: dict | None = None) -> list[float]:
    """Simulate verification against a ground-truth board. Returns confidences."""
    trace = [session.confidence()]
    while session.confidence() < target and len(session.history) < budget:
        choice = session.next_probe(strategy, rng)
        if not choice:
            break
        probe = choice[0]
        reading = session.predicted(truth, probe, lead_holes)
        if rng.random() < noise:
            reading = (not reading) if probe.mode == "continuity" else (math.inf if math.isfinite(reading) else 1000.0)
        elif probe.mode == "resistance" and math.isfinite(reading):
            reading = float(reading * math.exp(rng.normal(0, LOG_SIGMA / 3)))
        session.record(probe, reading)
        trace.append(session.confidence())
    return trace


def optimal_expected_tests(bins: np.ndarray, weights: np.ndarray, classes: np.ndarray) -> tuple[float, float]:
    """(optimal, greedy) expected noise-free measurements for a small problem.

    Exhaustive dynamic programming over candidate subsets; exponential, so only
    for checking the greedy rule on instances with at most ~14 candidates.
    """
    n = len(weights)
    if n > 16:
        raise ValueError("exact search is limited to 16 candidates")
    tests = np.unique(bins, axis=0)
    splits = [tuple(int(sum(1 << i for i in range(n) if row[i] == v)) for v in np.unique(row)) for row in tests]
    mass = lambda s: sum(weights[i] for i in range(n) if s >> i & 1)
    memo: dict[tuple[int, bool], float] = {}

    def entropy_after(parts):
        total = 0.0
        for q in parts:
            members = [i for i in range(n) if q >> i & 1]
            m = mass(q)
            pz = np.bincount(classes[members], weights=weights[members]) / m
            total += m * _entropy(pz)
        return total

    def solve(s: int, greedy: bool) -> float:
        if len({classes[i] for i in range(n) if s >> i & 1}) <= 1:
            return 0.0
        key = (s, greedy)
        if key not in memo:
            options = []
            for split in splits:
                parts = [s & part for part in split if s & part]
                if len(parts) > 1:
                    options.append(parts)
            if not options:
                memo[key] = 0.0
            else:
                if greedy:
                    options = [min(options, key=entropy_after)]
                m = mass(s)
                memo[key] = min(1 + sum(mass(q) / m * solve(q, greedy) for q in o) for o in options)
        return memo[key]

    full = (1 << n) - 1
    return solve(full, False), solve(full, True)
