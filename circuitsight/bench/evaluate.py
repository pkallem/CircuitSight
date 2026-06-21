"""Vision, reconstruction and verification experiments.

    python -m circuitsight.bench.evaluate calibrate
    python -m circuitsight.bench.evaluate vision
    python -m circuitsight.bench.evaluate active
    python -m circuitsight.bench.evaluate controlled

Cases are regenerated from their seeds, so no dataset needs to be on disk.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np

from ..board import strip_of
from ..candidates import DEFAULT_K, E12, Observation, generate
from ..circuit import Circuit
from ..graph import net_map, same_netlist
from ..active import STRATEGIES, Session, optimal_expected_tests, run
from ..vision.infer import DEFAULT_CALIBRATION, MODELS, Recognizer, hole_distribution, to_pitch
from ..vision.rectify import BoardNotFound, rectify
from ..vision.synth import BOARD
from .circuits import TOPOLOGIES, random_circuit
from .dataset import SPLITS, make_case

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"


def save(name: str, data) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=2))
    print(json.dumps(data, indent=2)[:4000])


def match_parts(obs: Observation, truth: Circuit, limit: float = 1.5) -> dict[str, tuple[str, bool]]:
    """observed id -> (truth id, ends swapped), matched by kind and position."""
    scored = []
    for p in obs.parts:
        ends = [BOARD.xy(max(d, key=d.get)) for d in p.holes]
        for c in truth.components:
            if c.kind != p.kind:
                continue
            t = [BOARD.xy(h) for h in c.pins]
            for swapped in (False, True):
                distance = sum(math.dist(e, x) for e, x in zip(ends, t[::-1] if swapped else t)) / 2
                scored.append((distance, p.id, c.id, swapped))
    result, taken = {}, set()
    for distance, pid, cid, swapped in sorted(scored):
        if distance <= limit and pid not in result and cid not in taken:
            result[pid] = (cid, swapped)
            taken.add(cid)
    return result


def observable(circuit: Circuit) -> Circuit:
    """Ground truth limited to what photos and an ohmmeter could recover:
    capacitor values are printed too small to read and are not measured."""
    out = Circuit.from_dict(circuit.to_dict())
    for c in out.components:
        if c.kind == "capacitor":
            c.value = None
    return out


def physical_leads(obs: Observation, truth: Circuit, view: dict, limit: float = 36.0) -> dict:
    """Which real hole each on-screen lead is in, matched in photo pixels."""
    pairs = []
    for p in obs.parts:
        positions = p.attrs.get("photo", {}).get("0")
        if positions is None:
            continue
        for t in (0, 1):
            for c in truth.components:
                if c.kind == p.kind:
                    pairs += [(math.dist(positions[t], view["terminals"][f"{c.id}:{u}"]), (p.id, t), (c.id, u))
                              for u in (0, 1)]
    holes, taken = {}, set()
    for distance, mine, theirs in sorted(pairs):
        if distance <= limit and mine not in holes and theirs not in taken:
            holes[mine] = truth.get(theirs[0]).pins[theirs[1]]
            taken.add(theirs)
    return holes


def terminal_pairs(circuit: Circuit, rename: dict) -> set:
    """Connected terminal pairs of the electrical netlist, in truth naming."""
    nets = net_map(circuit)
    terminals = []
    for c in circuit.components:
        if c.kind == "wire":
            continue
        cid, swapped = rename.get(c.id, (f"spurious-{c.id}", False))
        polarised = c.kind in ("led", "diode")
        for t, hole in enumerate(c.pins):
            slot = (1 - t if swapped else t) if polarised else 0
            terminals.append(((cid, slot, t), nets[strip_of(hole)]))
    if circuit.supply:
        terminals += [(("V+", 0, 0), nets[strip_of(circuit.supply.plus)]),
                      (("V-", 0, 0), nets[strip_of(circuit.supply.minus)])]
    # Unpolarised leads are interchangeable, so count connections per part.
    pairs = {}
    for (a, na), (b, nb) in itertools.combinations(terminals, 2):
        if na == nb and a[0] != b[0]:
            key = tuple(sorted([a[:2], b[:2]]))
            pairs[key] = pairs.get(key, 0) + 1
    return {(k, i) for k, n in pairs.items() for i in range(n)}


def ece(confidences, correct, bins: int = 10) -> float:
    c, y = np.asarray(confidences), np.asarray(correct, float)
    if not len(c):
        return float("nan")
    index = np.minimum((c * bins).astype(int), bins - 1)
    return float(sum(abs(y[index == b].mean() - c[index == b].mean()) * (index == b).mean()
                     for b in range(bins) if (index == b).any()))


def bootstrap(values, rng=np.random.default_rng(0), n: int = 2000) -> list[float]:
    """Mean and 95% interval, resampling cases."""
    v = np.asarray(values, float)
    means = rng.choice(v, (n, len(v))).mean(axis=1)
    return [float(v.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


# ---------------------------------------------------------------------------
def calibrate(cases: int) -> None:
    """Fit lead-position sigma and the classifier temperature on held-out renders."""
    recognizer = Recognizer()
    recognizer.calibration = dict(DEFAULT_CALIBRATION)
    samples: dict[str, list] = {k: [] for k in DEFAULT_CALIBRATION["sigma"]}
    kept = []
    for index in range(cases):
        circuit, photos, _ = make_case("calibration", index, views=1)
        try:
            rect, _ = rectify(photos[0])
        except BoardNotFound:
            continue
        parts, _ = recognizer.detect(rect)
        kept.append((rect, circuit))
        for part in parts:
            for end in part["ends"]:
                position = to_pitch(end)
                options = [(math.dist(position, BOARD.xy(h)), h) for c in circuit.components
                           if c.kind == part["kind"] for h in c.pins]
                distance, hole = min(options, default=(9, None))
                if distance < 1.0:
                    samples[part["kind"]].append((position, hole))
    sigma, total_nll = {}, {}
    grid = np.linspace(0.08, 1.0, 93)
    rates = (0.005, 0.01, 0.02, 0.05)
    for rate in rates:
        total_nll[rate] = 0.0
        for kind, items in samples.items():
            nll = [-sum(math.log(hole_distribution(p, v, rate).get(h, 1e-6)) for p, h in items) for v in grid]
            sigma[rate, kind] = float(grid[int(np.argmin(nll))]) if items else 0.35
            total_nll[rate] += min(nll)
    outlier = min(rates, key=total_nll.get)
    sigma = {kind: sigma[outlier, kind] for kind in samples}
    best = None
    for temperature in (1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0):
        recognizer.calibration = {"sigma": sigma, "temperature": temperature, "outlier": outlier}
        total = 0.0
        for rect, circuit in kept:
            for part in recognizer.detect(rect)[0]:
                if part["kind"] != "resistor":
                    continue
                middle = np.mean([to_pitch(e) for e in part["ends"]], axis=0)
                truth = [c for c in circuit.components if c.kind == "resistor"
                         and math.dist(middle, np.mean([BOARD.xy(h) for h in c.pins], axis=0)) < 1.5]
                if truth:
                    total -= math.log(part["values"].get(truth[0].value, 1e-4))
        if best is None or total < best[0]:
            best = (total, temperature)
    calibration = {"sigma": sigma, "temperature": best[1], "outlier": outlier, "cases": len(kept),
                   "lead_samples": {k: len(v) for k, v in samples.items()}}
    (MODELS / "calibration.json").write_text(json.dumps(calibration, indent=2))
    print(calibration)


# ---------------------------------------------------------------------------
def evaluate_case(recognizer, circuit, photos, views: int, k: int = DEFAULT_K):
    obs, _ = recognizer.observe(photos[:views])
    matches = match_parts(obs, circuit)
    session = Session(obs, circuit.supply, k=k)
    best = session.map_hypothesis().circuit
    return obs, matches, session, best


def reference_session(obs: Observation, matches: dict, truth: Circuit, session: Session) -> bool:
    """Is the true netlist (with values) represented among the candidates?"""
    return any(same_netlist(h.circuit, truth) for h in session.hyps)


def vision(cases: int) -> None:
    recognizer = Recognizer()
    report = {"cases_per_split": cases, "calibration": recognizer.calibration, "splits": {}}
    for split in SPLITS:
        if split == "calibration":
            continue
        for views in (1, 3):
            tp = fp = fn = ptp = pfp = pfn = failures = 0
            errors, hole_ok, hole_conf, value_ok, polarity_ok = [], [], [], [], []
            exact, topo, recall, classes, confidence = [], [], [], [], []
            started = time.time()
            for index in range(cases):
                circuit, photos, record = make_case(split, index)
                circuit = observable(circuit)
                try:
                    obs, matches, session, best = evaluate_case(recognizer, circuit, photos, views)
                except (BoardNotFound, ValueError):
                    failures += 1
                    fn += len(circuit.components)
                    exact.append(0); topo.append(0); recall.append(0)
                    continue
                tp += len(matches); fp += len(obs.parts) - len(matches); fn += len(circuit.components) - len(matches)
                for part in obs.parts:
                    if part.id not in matches:
                        continue
                    cid, swapped = matches[part.id]
                    truth = circuit.get(cid)
                    pins = truth.pins[::-1] if swapped else truth.pins
                    for t in (0, 1):
                        top = max(part.holes[t], key=part.holes[t].get)
                        hole_ok.append(top == pins[t])
                        hole_conf.append(part.holes[t][top])
                        errors.append(math.dist(BOARD.xy(top), BOARD.xy(pins[t])))
                    if part.kind == "resistor":
                        value_ok.append(max(part.values, key=part.values.get) == truth.value)
                    if part.kind == "led":
                        polarity_ok.append(not swapped)
                a, b = terminal_pairs(best, matches), terminal_pairs(circuit, {c.id: (c.id, False) for c in circuit.components})
                ptp += len(a & b); pfp += len(a - b); pfn += len(b - a)
                correct = same_netlist(best, circuit)
                exact.append(correct)
                topo.append(same_netlist(best, circuit, values=False))
                recall.append(reference_session(obs, matches, circuit, session))
                classes.append(int(session.z.max() + 1))
                confidence.append((session.confidence(), correct))
            report["splits"][f"{split}/{views}view"] = {
                "component_precision": tp / max(tp + fp, 1), "component_recall": tp / max(tp + fn, 1),
                "lead_hole_accuracy": float(np.mean(hole_ok)) if hole_ok else 0,
                "lead_error_pitches": float(np.mean(errors)) if errors else None,
                "resistor_value_accuracy": float(np.mean(value_ok)) if value_ok else None,
                "led_polarity_accuracy": float(np.mean(polarity_ok)) if polarity_ok else None,
                "connection_precision": ptp / max(ptp + pfp, 1), "connection_recall": ptp / max(ptp + pfn, 1),
                "exact_netlist": bootstrap(exact), "exact_topology": bootstrap(topo),
                "truth_in_candidates": float(np.mean(recall)),
                "lead_ece": ece(hole_conf, hole_ok),
                "netlist_ece": ece([c for c, _ in confidence], [y for _, y in confidence]),
                "mean_netlist_classes": float(np.mean(classes)) if classes else 0,
                "board_failures": failures, "seconds_per_case": (time.time() - started) / cases,
            }
            print(split, views, json.dumps(report["splits"][f"{split}/{views}view"]), flush=True)
    save("vision", report)


def _compare(sessions_and_truth: list, seed: int = 0, budgets=(0, 1, 2, 3, 4, 6, 8, 12, 20, 30)) -> dict:
    """Run every strategy on the same cases with the same simulated meter."""
    out = {}
    for strategy in STRATEGIES:
        correct = {b: [] for b in budgets}
        used, reached, inconsistent = [], [], []
        for n, (make, truth, _, leads) in enumerate(sessions_and_truth):
            session = make()
            rng = np.random.default_rng([seed, n])
            answers = [same_netlist(session.map_hypothesis().circuit, truth)]
            while session.confidence() < 0.95 and len(session.history) < max(budgets):
                run(session, truth, strategy, rng, budget=len(session.history) + 1, lead_holes=leads)
                if len(session.history) < len(answers):
                    break
                answers.append(same_netlist(session.map_hypothesis().circuit, truth))
            for b in budgets:
                correct[b].append(answers[min(b, len(answers) - 1)])
            used.append(len(session.history))
            reached.append(session.confidence() >= 0.95)
            inconsistent.append(session.inconsistent)
        out[strategy] = {"exact_netlist_at_budget": {str(b): bootstrap(v) for b, v in correct.items()},
                         "measurements_until_stop": bootstrap(used),
                         "reached_95pct_confidence": float(np.mean(reached)),
                         "flagged_inconsistent": float(np.mean(inconsistent)), "_used": used}
        print(strategy, out[strategy]["measurements_until_stop"], flush=True)
    base = np.array(out["eig"]["_used"])
    for strategy in STRATEGIES:
        out[strategy]["extra_measurements_vs_eig"] = bootstrap(np.array(out[strategy].pop("_used")) - base)
    return out


def active(cases: int) -> None:
    """Verification on top of real detector output from the rendered benchmark."""
    recognizer = Recognizer()
    report = {}
    for split in ("standard", "ambiguous", "occlusion", "unfamiliar"):
        items = []
        total = failed = 0
        for index in range(cases):
            circuit, photos, record = make_case(split, index)
            circuit = observable(circuit)
            total += 1
            try:
                obs, _ = recognizer.observe(photos[:1])
                hyps = generate(obs, circuit.supply)
            except (BoardNotFound, ValueError):
                failed += 1
                continue
            make = lambda obs=obs, hyps=hyps, s=circuit.supply: Session(obs, s, hypotheses=hyps)
            found = any(same_netlist(h.circuit, circuit) for h in hyps)
            items.append((make, circuit, found, physical_leads(obs, circuit, record["views"][0])))
        print(split, "truth in candidates", np.mean([i[2] for i in items]), flush=True)
        report[split] = {"cases": total, "vision_failures": failed,
                         "truth_in_candidates": float(np.mean([i[2] for i in items])),
                         "all_cases": _compare(items),
                         "cases_with_truth_in_candidates": _compare([i for i in items if i[2]])}
    save("active", report)


def perturbed(circuit: Circuit, rng: np.random.Generator, ambiguous: int, correlated: bool,
              calibrated: bool = True) -> tuple[Observation, dict]:
    """Ground truth with controlled ambiguity: no detector involved.

    Ambiguous leads get probability over the true hole and its neighbouring
    columns. With calibrated=True the truth is drawn from the stated
    probabilities, so a 70% option is right 70% of the time. With False the
    true option's probability is arbitrary (a miscalibrated vision system).
    """
    obs = Observation.certain(circuit)
    leads = {(c.id, t): h for c in circuit.components for t, h in enumerate(c.pins)}
    slots = [(i, t) for i in range(len(obs.parts)) for t in (0, 1) if circuit.components[i].pins[t][0] not in "TB"]
    taken = {h for c in circuit.components for h in c.pins}
    for i, t in [slots[j] for j in rng.choice(len(slots), min(ambiguous, len(slots)), replace=False)]:
        true = circuit.components[i].pins[t]
        row, column = true[0], int(true[1:])
        options = [f"{row}{column + d}" for d in (-1, 1) if 1 <= column + d <= 63 and f"{row}{column + d}" not in taken]
        options.insert(0, true)
        p = rng.dirichlet(np.ones(len(options)) * 1.5)
        if calibrated:
            rank = int(rng.choice(len(p), p=p))
            p[0], p[rank] = p[rank], p[0]
        obs.parts[i].holes[t] = {h: float(v) for h, v in zip(options, p)}
    for part in obs.parts:
        if part.kind == "resistor" and rng.random() < 0.4:
            true = next(iter(part.values))
            other = E12[min(E12.index(true) + 12, len(E12) - 1)]  # multiplier band misread
            if other != true:
                w = float(rng.uniform(0.5, 0.95))
                if calibrated and rng.random() > w:
                    w = 1 - w
                part.values = {true: w, other: 1 - w}
    if correlated:  # two wire ends that vision may have attached to the wrong wire
        wires = [i for i, p in enumerate(obs.parts) if p.kind == "wire"]
        if len(wires) >= 2:
            i, j = (int(x) for x in rng.choice(wires, 2, replace=False))
            p = float(rng.uniform(0.2, 0.5))
            if calibrated and rng.random() < p:  # vision really did mix them up
                obs.parts[i].holes[1], obs.parts[j].holes[1] = obs.parts[j].holes[1], obs.parts[i].holes[1]
                a, b = (obs.parts[i].id, 1), (obs.parts[j].id, 1)
                leads[a], leads[b] = leads[b], leads[a]
            obs.swaps.append({"prob": p, "a": [obs.parts[i].id, 1], "b": [obs.parts[j].id, 1]})
    return obs, leads


CONDITIONS = (("2_ambiguous_leads", 2, False), ("4_ambiguous_leads", 4, False), ("6_leads_and_wire_swap", 6, True))


def controlled(cases: int, k: int = DEFAULT_K, calibrated: bool = True) -> None:
    """Policy comparison where the ambiguity is known exactly."""
    report = {}
    for name, ambiguous, correlated in CONDITIONS:
        items, coverage = [], []
        for n in range(cases):
            rng = np.random.default_rng([7, ambiguous, n])
            circuit, _ = random_circuit(rng, tuple(TOPOLOGIES))
            obs, leads = perturbed(circuit, rng, ambiguous, correlated, calibrated)
            base = Session(obs, circuit.supply, k=k)
            coverage.append(base.coverage)
            items.append((base.fresh, circuit, any(same_netlist(h.circuit, circuit) for h in base.hyps), leads))
        report[name] = {"cases": cases, "candidate_budget": k, "mean_coverage": float(np.mean(coverage)),
                        "truth_in_candidates": float(np.mean([i[2] for i in items])), "strategies": _compare(items)}
    if k == DEFAULT_K and calibrated:  # greedy against the exact optimum on small instances
        gaps = []
        for n in range(cases * 3):
            rng = np.random.default_rng([11, n])
            circuit, _ = random_circuit(rng, tuple(TOPOLOGIES))
            session = Session(perturbed(circuit, rng, 3, False)[0], circuit.supply, k=12)
            if session.z.max() >= 1:
                gaps.append(optimal_expected_tests(session.bins, session.post, session.z))
        g = np.array(gaps)
        report["greedy_vs_optimal_noise_free"] = {
            "instances": len(g), "max_candidates": 12, "optimal_mean": float(g[:, 0].mean()),
            "greedy_mean": float(g[:, 1].mean()), "worst_ratio": float((g[:, 1] / np.maximum(g[:, 0], 1e-9)).max()),
            "fraction_greedy_optimal": float((g[:, 1] - g[:, 0] < 1e-9).mean())}
    name = "controlled" + ("" if calibrated else "_miscalibrated") + ("" if k == DEFAULT_K else f"_k{k}")
    save(name, report)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["calibrate", "vision", "active", "controlled"])
    parser.add_argument("--cases", type=int, default=100)
    parser.add_argument("--k", type=int, default=DEFAULT_K, help="candidate budget (controlled)")
    parser.add_argument("--miscalibrated", action="store_true", help="controlled: arbitrary priors")
    args = parser.parse_args()
    cv2.setNumThreads(4)
    if args.what == "controlled":
        return controlled(args.cases, args.k, not args.miscalibrated)
    {"calibrate": calibrate, "vision": vision, "active": active}[args.what](args.cases)


if __name__ == "__main__":
    main()
