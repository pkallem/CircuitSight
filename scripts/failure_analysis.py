"""Why is the true circuit missing from the candidates, and does the user get warned?

Writes docs/results/failures.json.
"""
import collections

from circuitsight.active import Session
from circuitsight.bench import evaluate as E

CASES = 100


def main():
    recognizer = E.Recognizer()
    report = {}
    for split in ("standard", "ambiguous", "occlusion", "unfamiliar"):
        stats = collections.Counter()
        spans = collections.defaultdict(lambda: [0, 0])  # capacitor column span -> [matched, total]
        for index in range(CASES):
            circuit, photos, _ = E.make_case(split, index)
            circuit = E.observable(circuit)
            obs, _ = recognizer.observe(photos[:1])
            matches = E.match_parts(obs, circuit)
            found = {truth for truth, _ in matches.values()}
            for part in circuit.components:
                if part.kind == "capacitor":
                    a, b = (E.BOARD.xy(h) for h in part.pins)
                    span = abs(a[0] - b[0])
                    band = "under_7" if span < 7 else "7_to_12" if span < 13 else "13_or_more"
                    spans[band][0] += part.id in found
                    spans[band][1] += 1
            session = Session(obs, circuit.supply)
            stats["coverage_warning"] += session.coverage < 0.95
            if any(E.same_netlist(h.circuit, circuit) for h in session.hyps):
                continue
            stats["truth_missing"] += 1
            stats["truth_missing_with_part_missed_or_spurious"] += (
                len(found) < len(circuit.components) or len(obs.parts) > len(matches))
            stats["truth_missing_with_coverage_warning"] += session.coverage < 0.95
        report[split] = {"cases": CASES, **{k: int(stats[k]) for k in (
            "truth_missing", "truth_missing_with_part_missed_or_spurious",
            "truth_missing_with_coverage_warning", "coverage_warning")},
            "capacitors_matched_by_column_span": {k: {"matched": v[0], "total": v[1]} for k, v in spans.items()}}
    E.save("failures", report)


if __name__ == "__main__":
    main()
