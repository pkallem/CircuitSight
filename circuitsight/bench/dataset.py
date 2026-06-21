"""Write a reproducible benchmark to disk.

    python -m circuitsight.bench.dataset --out data/benchmark

Every case is fully determined by its split name and index.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from ..vision.synth import Conditions, Scene, render
from .circuits import FAMILIAR, UNFAMILIAR, random_circuit

VIEWS = 3
# split -> (topologies, photo conditions)
BASE = Conditions()
SPLITS = {
    "calibration": (tuple(FAMILIAR), BASE),
    "standard": (tuple(FAMILIAR), BASE),
    "lighting": (tuple(FAMILIAR), replace(BASE, brightness=0.55, gradient=0.55, noise=9.0)),
    "angle": (tuple(FAMILIAR), replace(BASE, tilt=0.13, parallax=0.8)),
    "occlusion": (tuple(FAMILIAR), replace(BASE, occluders=3)),
    "unfamiliar": (tuple(UNFAMILIAR), BASE),
    "ambiguous": (tuple(FAMILIAR), replace(BASE, parallax=0.9, blur=1.2)),
}


def make_case(split: str, index: int, views: int = VIEWS):
    seed = int.from_bytes(hashlib.sha256(f"{split}/{index}".encode()).digest()[:8], "little")
    rng = np.random.default_rng(seed)
    topologies, conditions = SPLITS[split]
    if split == "calibration":  # mixed conditions; its seeds differ from every test split
        mix = ("standard", "lighting", "angle", "occlusion", "ambiguous")
        conditions = SPLITS[mix[index % len(mix)]][1]
    circuit, topology = random_circuit(rng, topologies)
    scene = Scene.make(circuit, rng)
    shots = [render(scene, rng, conditions) for _ in range(views)]
    record = {"split": split, "index": index, "seed": seed, "topology": topology,
              "circuit": circuit.to_dict(), "views": [truth for _, truth in shots]}
    return circuit, [photo for photo, _ in shots], record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/benchmark")
    parser.add_argument("--per-split", type=int, default=50)
    args = parser.parse_args()
    for split in SPLITS:
        folder = Path(args.out, split)
        folder.mkdir(parents=True, exist_ok=True)
        for index in range(args.per_split):
            _, photos, record = make_case(split, index)
            record["images"] = []
            for v, photo in enumerate(photos):
                name = f"{index:03d}_{v}.jpg"
                cv2.imwrite(str(folder / name), photo, [cv2.IMWRITE_JPEG_QUALITY, 92])
                record["images"].append(name)
            (folder / f"{index:03d}.json").write_text(json.dumps(record))
        print(split, args.per_split)


if __name__ == "__main__":
    main()
