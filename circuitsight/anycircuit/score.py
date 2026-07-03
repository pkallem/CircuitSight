"""Compare readings with an answer key.

    python -m circuitsight.anycircuit.score TRUTHSET_DIR
TRUTHSET_DIR holds truth.json and images/<case>.jpg. The model sees only the image.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

from . import design, reader


def interchangeable_ends(d: dict) -> dict:
    """Which end of a potentiometer goes to the supply is a free choice: ignore it."""
    pots = {p["id"] for p in d["parts"] if p["type"] == "potentiometer"}
    end = lambda e: {**e, "pin": "1"} if e["part"] in pots and e["pin"] == "2" else e
    return {**d, "wires": [{**w, "a": end(w["a"]), "b": end(w["b"])} for w in d["wires"]]}


def score(truth: dict, merged: dict) -> dict:
    """Precision and recall over pairs of pins on a common net, after matching parts by type."""
    # A key may number a part's pins where a reader names them: {"aliases": {"LCD1": {"RS": "4"}}}.
    aliases = truth.get("aliases", {})
    if aliases:
        ids = design.align(design.normalise(truth), design.normalise(merged))
        rename = lambda e: {**e, "pin": aliases.get(ids.get(e["part"]), {}).get(e["pin"].upper(), e["pin"])}
        merged = {**merged, "wires": [{**w, "a": rename(w["a"]), "b": rename(w["b"])} for w in merged["wires"]]}
    truth, merged = interchangeable_ends(design.normalise(truth)), interchangeable_ends(merged)
    mapping = design.align(truth, merged)
    same = {p["id"]: p["id"] for p in truth["parts"]}
    want = design._pairs(truth, same)

    def pairs(wires):
        return design._pairs({**merged, "wires": wires}, mapping)

    drawn = pairs(merged["wires"])
    firm = pairs([w for w in merged["wires"] if w["status"] == "agreed"])
    return {"truth_pairs": len(want), "drawn": len(drawn), "drawn_correct": len(drawn & want),
            "read_twice": len(firm), "read_twice_correct": len(firm & want),
            "parts": len(truth["parts"]), "parts_found": len(set(mapping.values()))}


def main() -> None:
    root = Path(sys.argv[1])
    cases = json.loads((root / "truth.json").read_text())
    out = root / "results"
    out.mkdir(exist_ok=True)
    rows = {}
    for case in cases:
        name = case["case"]
        saved = out / f"{name}.json"
        if saved.exists():  # never pay for the same reading twice
            merged = json.loads(saved.read_text())["design"]
        else:
            image = cv2.imread(str(root / "images" / f"{name}.jpg"))
            merged, reads = reader.reconstruct([image])
            saved.write_text(json.dumps({"design": merged, "reads": reads}, indent=2))
        rows[name] = score(case, merged)
        print(name, rows[name], flush=True)
    total = {k: sum(r[k] for r in rows.values()) for k in next(iter(rows.values()))}
    ratio = lambda a, b: round(total[a] / max(total[b], 1), 3)
    summary = {"cases": len(rows), "precision": ratio("drawn_correct", "drawn"),
               "recall": ratio("drawn_correct", "truth_pairs"),
               "read_twice_precision": ratio("read_twice_correct", "read_twice"),
               "parts_found": ratio("parts_found", "parts"),
               "exact_cases": sum(r["drawn_correct"] == r["drawn"] == r["truth_pairs"] for r in rows.values())}
    (out / "summary.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
