"""python -m circuitsight.anycircuit_cli PHOTO [PHOTO...] --out DIR"""
import argparse
import json
from pathlib import Path

import cv2

from .anycircuit import design, diagram, reader


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("photos", nargs="+")
    parser.add_argument("--out", required=True)
    parser.add_argument("--reads", type=int, default=2, choices=[1, 2])
    args = parser.parse_args()
    images = [cv2.imread(p) for p in args.photos]
    if any(i is None for i in images):
        parser.error("could not read one of the photos")
    merged, reads = reader.reconstruct(images, args.reads)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "design.json").write_text(json.dumps(merged, indent=2))
    (out / "reads.json").write_text(json.dumps(reads, indent=2))
    (out / "diagram.svg").write_text(diagram.svg(merged))
    print(merged["summary"])
    for p in merged["parts"]:
        print(f"  {p['id']:6} {p['type']:22} {p.get('name', '')} [{p.get('certainty')}]")
    for w in merged["wires"]:
        print(f"  {w['status']:9} {w['a']['part']}.{w['a']['pin']} - {w['b']['part']}.{w['b']['pin']}  ({w.get('how')})")
    for f in design.check(merged):
        print(f"  {f['severity'].upper()}: {f['message']}")
    print("unseen:", merged.get("could_not_see"))
    print("cost/seconds:", [(r.get("_cost_usd"), r.get("_seconds")) for r in reads])


if __name__ == "__main__":
    main()
