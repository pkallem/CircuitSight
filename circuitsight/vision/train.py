"""Train the detector and part classifier on synthetic data.

    python -m circuitsight.vision.train --images 6000 --steps 7000
"""
from __future__ import annotations

import argparse
import json
import time
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

from ..bench.circuits import FAMILIAR, random_circuit
from .crops import part_crop
from .model import (CENTRE_KINDS, OFFSET_SCALE, STRIDE, TERMINAL_KINDS, Detector, PartClassifier,
                    best_device, normalise)
from .rectify import rectify
from .synth import RECT_H, RECT_W, Conditions, Scene, render, resistor_digits

MODELS = Path(__file__).resolve().parents[2] / "models"


def training_conditions(rng) -> Conditions:
    return Conditions(tilt=rng.uniform(0.01, 0.11), brightness=rng.uniform(0.6, 1.25),
                      gradient=rng.uniform(0, 0.45), noise=rng.uniform(1, 10), blur=rng.uniform(0.3, 1.2),
                      parallax=rng.uniform(0, 0.6), occluders=int(rng.choice([0, 0, 0, 1, 2])))


def sample(seed: int):
    """One rectified training image with part positions in its own pixels."""
    rng = np.random.default_rng(seed)
    circuit, _ = random_circuit(rng, list(FAMILIAR))
    photo, truth = render(Scene.make(circuit, rng), rng, training_conditions(rng))
    rect, matrix = rectify(photo)
    parts = []
    for c in circuit.components:
        points = np.array([[truth["terminals"][f"{c.id}:{t}"]] for t in (0, 1)], np.float32)
        ends = cv2.perspectiveTransform(points, matrix)[:, 0]
        parts.append((c.kind, ends, c.value))
    return rect, parts


def targets(parts):
    h, w = RECT_H // STRIDE, RECT_W // STRIDE
    heat = np.zeros((7, h, w), np.float32)
    regression = np.zeros((6, h, w), np.float32)
    mask = np.zeros((6, h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w]

    def splat(channel, x, y):
        cx, cy = int(np.clip(x, 0, w - 1)), int(np.clip(y, 0, h - 1))
        x0, x1, y0, y1 = max(cx - 3, 0), min(cx + 4, w), max(cy - 3, 0), min(cy + 4, h)
        g = np.exp(-((xx[y0:y1, x0:x1] - cx) ** 2 + (yy[y0:y1, x0:x1] - cy) ** 2) / (2 * 1.0 ** 2))
        heat[channel, y0:y1, x0:x1] = np.maximum(heat[channel, y0:y1, x0:x1], g)
        return cx, cy

    for kind, ends, _ in parts:
        cells = ends / STRIDE
        for x, y in cells:
            cx, cy = splat(TERMINAL_KINDS.index(kind), x, y)
            regression[:2, cy, cx] = x - cx - 0.5, y - cy - 0.5
            mask[:2, cy, cx] = 1
        if kind != "wire":
            order = np.lexsort((cells[:, 1], cells[:, 0]))  # unordered pair: left first
            mid = cells.mean(axis=0)
            cx, cy = splat(4 + CENTRE_KINDS.index(kind), *mid)
            regression[2:, cy, cx] = (cells[order] - (cx + 0.5, cy + 0.5)).ravel() / OFFSET_SCALE
            mask[2:, cy, cx] = 1
    return heat, regression, mask


def crop_samples(rect, parts, rng):
    for kind, ends, value in parts:
        if kind not in ("resistor", "led"):
            continue
        a, b = ends + rng.normal(0, 1.5, (2, 2))
        # Ground-truth order is (anode, cathode), or first band to gold band.
        flipped = bool(rng.random() < 0.5)
        if flipped:
            a, b = b, a
        digits = (-100, -100, -100)
        if kind == "resistor" and not flipped:  # digits are only defined the right way round
            digits = resistor_digits(value)
        yield part_crop(rect, a, b), (*digits, int(flipped))


def focal_loss(logits, target):
    p = torch.sigmoid(logits).clamp(1e-5, 1 - 1e-5)
    positive = (target > 0.99).float()
    loss = -(positive * (1 - p) ** 2 * torch.log(p)
             + (1 - positive) * (1 - target) ** 4 * p ** 2 * torch.log(1 - p))
    return loss.sum() / positive.sum().clamp(min=1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=int, default=6000)
    parser.add_argument("--steps", type=int, default=7000)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--classifier-only", action="store_true")
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    device = best_device()
    started = time.time()
    with Pool() as pool:
        data = pool.map(sample, range(1_000_000 + args.seed, 1_000_000 + args.seed + args.images), chunksize=8)
    print(f"rendered {len(data)} images in {time.time() - started:.0f}s", flush=True)
    MODELS.mkdir(exist_ok=True)

    # --- part classifier ------------------------------------------------
    crops, labels = [], []
    for rect, parts in data:
        for crop, label in crop_samples(rect, parts, rng):
            crops.append(crop)
            labels.append(label)
    crops, labels = torch.from_numpy(np.stack(crops)), torch.tensor(labels)
    classifier = PartClassifier().to(device)
    optimiser = torch.optim.AdamW(classifier.parameters(), lr=1.5e-3)
    steps = max(args.steps // 2, 1)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, 1.5e-3, total_steps=steps)
    for step in range(steps):
        pick = torch.randint(len(crops), (128,))
        x = normalise(crops[pick].to(device))
        x = x * torch.empty(len(x), 3, 1, 1, device=device).uniform_(0.85, 1.15)
        y = labels[pick].to(device)
        outputs = classifier(x)
        loss = sum(nn.functional.cross_entropy(o, y[:, i], ignore_index=-100, reduction="sum")
                   for i, o in enumerate(outputs)) / len(x)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 500 == 0:
            print(f"classifier step {step}/{steps} loss {loss.item():.3f}", flush=True)
    torch.save(classifier.cpu().state_dict(), MODELS / "classifier.pt")
    if args.classifier_only:
        return

    # --- detector -------------------------------------------------------
    images = np.stack([rect for rect, _ in data])
    encoded = [targets(parts) for _, parts in data]
    heat = np.stack([e[0] for e in encoded])
    regression = np.stack([e[1] for e in encoded])
    mask = np.stack([e[2] for e in encoded])
    detector = Detector().to(device)
    optimiser = torch.optim.AdamW(detector.parameters(), lr=3e-3, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, 3e-3, total_steps=args.steps, pct_start=0.1)
    size = 320
    for step in range(args.steps):
        pick = rng.integers(len(images), size=args.batch)
        xs, hs, rs, ms = [], [], [], []
        for i in pick:
            occupied = np.flatnonzero(heat[i].max(axis=(0, 1)) > 0.99) * STRIDE
            centre = int(rng.choice(occupied)) if len(occupied) else RECT_W // 2
            x0 = int(np.clip(centre - rng.integers(40, size - 40), 0, RECT_W - size)) // STRIDE * STRIDE
            xs.append(images[i, :, x0:x0 + size])
            sl = slice(x0 // STRIDE, (x0 + size) // STRIDE)
            hs.append(heat[i, :, :, sl])
            rs.append(regression[i, :, :, sl])
            ms.append(mask[i, :, :, sl])
        x = normalise(torch.from_numpy(np.stack(xs)).to(device))
        x = x * torch.empty(len(x), 3, 1, 1, device=device).uniform_(0.85, 1.15)
        h, r, m = (torch.from_numpy(np.stack(v)).to(device) for v in (hs, rs, ms))
        out = detector(x)
        loss_heat = focal_loss(out[:, :7], h)
        loss_reg = (torch.abs(out[:, 7:] - r) * m).sum() / m.sum().clamp(min=1)
        loss = loss_heat + loss_reg * 2
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 250 == 0:
            print(f"detector step {step}/{args.steps} heat {loss_heat.item():.3f} reg {loss_reg.item():.3f} "
                  f"t {time.time() - started:.0f}s", flush=True)
    torch.save(detector.cpu().state_dict(), MODELS / "detector.pt")
    (MODELS / "training.json").write_text(json.dumps(
        {**vars(args), "device": device, "seconds": round(time.time() - started),
         "data": "synthetic renders of the FAMILIAR topologies only"}, indent=2))
    print(f"done in {time.time() - started:.0f}s", flush=True)


if __name__ == "__main__":
    main()
