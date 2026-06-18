"""Photographs -> probabilistic observation of the board."""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import cv2
import networkx as nx
import numpy as np
import torch

from ..board import X_MIN, Y_MIN
from ..candidates import E12, Observation, ObservedPart
from .crops import part_crop
from .model import (CENTRE_KINDS, OFFSET_SCALE, STRIDE, TERMINAL_KINDS, Detector, PartClassifier,
                    best_device, normalise)
from .rectify import rectify
from .synth import BOARD, LED_BGR, RECT_PX, resistor_digits

MODELS = Path(__file__).resolve().parents[2] / "models"
SWAP_FLOOR = 0.01  # pairing can be plainly wrong
MISREAD = 0.02  # probability that the band reading is simply wrong
PREFIX = {"resistor": "R", "led": "D", "capacitor": "C", "wire": "W"}
DEFAULT_CALIBRATION = {"sigma": {k: 0.35 for k in TERMINAL_KINDS}, "temperature": 1.0, "outlier": 0.01}


class ModelsMissing(RuntimeError):
    pass


def to_pitch(point) -> tuple[float, float]:
    return float(point[0]) / RECT_PX + X_MIN, float(point[1]) / RECT_PX + Y_MIN


def hole_distribution(position, sigma: float, outlier: float = 0.01) -> dict[str, float]:
    """Calibrated probability that a lead seen at `position` sits in each hole."""
    near = BOARD.nearest(*position, k=12)
    logits = np.array([-d * d / (2 * sigma * sigma) for _, d in near])
    p = np.exp(logits - logits.max())
    p /= p.sum()
    # Detectors can be plainly wrong, not just slightly off: keep a little
    # probability on the nearest holes so that measurements can correct it.
    p *= 1 - outlier
    p[:6] += outlier / 6
    return {h: float(v) for (h, _), v in zip(near, p) if v > 1e-4}


class Recognizer:
    def __init__(self, models: Path = MODELS, device: str | None = None):
        if not (models / "detector.pt").exists() or not (models / "classifier.pt").exists():
            raise ModelsMissing("no trained weights; run: python -m circuitsight.vision.train")
        self.device = device or best_device()
        self.detector = Detector()
        self.detector.load_state_dict(torch.load(models / "detector.pt", weights_only=True))
        self.classifier = PartClassifier()
        self.classifier.load_state_dict(torch.load(models / "classifier.pt", weights_only=True))
        self.detector.to(self.device).eval()
        self.classifier.to(self.device).eval()
        path = models / "calibration.json"
        self.calibration = json.loads(path.read_text()) if path.exists() else DEFAULT_CALIBRATION

    # ---- raw network outputs -----------------------------------------
    def _peaks(self, rect: np.ndarray, threshold: float = 0.3):
        with torch.no_grad():
            out = self.detector(normalise(torch.from_numpy(rect[None]).to(self.device)))[0]
            heat = torch.sigmoid(out[:7])
            top = torch.nn.functional.max_pool2d(heat[None], 3, 1, 1)[0]
            heat = (heat * (heat >= top)).cpu().numpy()
            reg = out[7:].cpu().numpy()
        found = []
        for channel in range(7):
            cells = [(float(heat[channel, y, x]), x, y) for y, x in zip(*np.nonzero(heat[channel] > threshold))]
            kept = []
            for score, x, y in sorted(cells, reverse=True):
                if all(math.hypot(x - a, y - b) > 2 for _, a, b in kept):
                    kept.append((score, x, y))
            found.append(kept)
        return found, reg

    def detect(self, rect: np.ndarray) -> tuple[list[dict], list[dict]]:
        """Parts (terminals in rectified pixels) and possible wire mix-ups."""
        peaks, reg = self._peaks(rect)
        terminals = {kind: [((np.array([x + 0.5 + reg[0, y, x], y + 0.5 + reg[1, y, x]]) * STRIDE), s)
                            for s, x, y in peaks[i]] for i, kind in enumerate(TERMINAL_KINDS)}
        parts = []
        for c, kind in enumerate(CENTRE_KINDS):
            free = list(range(len(terminals[kind])))
            for score, x, y in peaks[4 + c]:
                guess = (reg[2:, y, x].reshape(2, 2) * OFFSET_SCALE + (x + 0.5, y + 0.5)) * STRIDE
                ends = []
                for g in guess:
                    distance = [(np.linalg.norm(terminals[kind][i][0] - g), i) for i in free]
                    d, i = min(distance, default=(math.inf, -1))
                    if d < 2.5 * STRIDE:
                        free.remove(i)
                        ends.append(terminals[kind][i][0])
                    else:
                        ends.append(g)
                parts.append({"kind": kind, "ends": [np.asarray(e, float) for e in ends], "score": score,
                              "values": {}, "flip": 0.0, "attrs": {}})
        for part in parts:
            self._describe(rect, part)
        wires, swaps = pair_wires(rect, terminals["wire"])
        return parts + wires, swaps

    def _describe(self, rect: np.ndarray, part: dict) -> None:
        a, b = part["ends"]
        temperature = self.calibration["temperature"]
        if part["kind"] == "resistor":
            crops = np.stack([part_crop(rect, a, b), part_crop(rect, b, a)])
        elif part["kind"] == "led":
            crops = part_crop(rect, a, b)[None]
        else:
            return
        with torch.no_grad():
            d1, d2, mult, flip = self.classifier(normalise(torch.from_numpy(crops).to(self.device)))
            log = [torch.log_softmax(t / temperature, 1).cpu().numpy() for t in (d1, d2, mult)]
            polarity = torch.softmax(flip / temperature, 1).cpu().numpy()
        if part["kind"] == "resistor":
            digits = [resistor_digits(v) for v in E12]
            upright = polarity[:, 0] / max(polarity[:, 0].sum(), 1e-9)  # which crop reads left to right
            score = np.array([sum(upright[o] * np.exp(log[0][o, i] + log[1][o, j] + log[2][o, k]) for o in (0, 1))
                              for i, j, k in digits])
            score = score + 1e-12
            score /= score.sum()
            top = np.argsort(-score)[:5]
            # A flat misread probability, so that temperature need not absorb
            # the rare confident mistake by flattening every other reading.
            mixed = (1 - MISREAD) * score[top] / score[top].sum() + MISREAD / len(top)
            part["values"] = {float(E12[i]): float(v) for i, v in zip(top, mixed)}
        else:
            p = float(polarity[0, 1])
            if p > 0.5:
                part["ends"] = [b, a]
                p = 1 - p
            part["flip"] = p
            part["attrs"]["color"] = led_color(rect, a, b)

    # ---- observation --------------------------------------------------
    def observe(self, photos: list[np.ndarray], corners: list | None = None) -> tuple[Observation, list[dict]]:
        """Fuse one or more photos of the same, unchanged board."""
        views, info = [], []
        for n, photo in enumerate(photos):
            manual = corners[n] if corners and corners[n] is not None else None
            rect, matrix = rectify(photo, manual)
            parts, swaps = self.detect(rect)
            inverse = np.linalg.inv(matrix)
            for part in parts:
                points = np.array([part["ends"]], np.float32)
                part["photo"] = cv2.perspectiveTransform(points, inverse)[0].tolist()
            views.append((parts, swaps))
            info.append({"parts": len(parts), "width": photo.shape[1], "height": photo.shape[0]})
        return fuse(views, self.calibration), info


def led_color(rect, a, b) -> str:
    x, y = ((np.asarray(a) + b) / 2).astype(int)
    patch = rect[max(y - 8, 0):y + 9, max(x - 8, 0):x + 9].reshape(-1, 3).astype(float)
    saturated = patch[(patch.max(axis=1) - patch.min(axis=1)) > 80]
    if not len(saturated):
        return "red"
    mean = np.median(saturated, axis=0)
    unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
    return min(LED_BGR, key=lambda k: np.linalg.norm(unit(LED_BGR[k]) - unit(mean)))


def end_color(lab: np.ndarray, x: int, y: int) -> np.ndarray:
    """Colour of a wire end. Its housing is black whatever the wire colour, so
    prefer the most colourful pixels when there are any."""
    patch = lab[max(y - 4, 0):y + 5, max(x - 4, 0):x + 5].reshape(-1, 3)
    chroma = np.linalg.norm(patch[:, 1:] - 128, axis=1)
    vivid = patch[chroma > 30]
    if len(vivid) >= 6:
        return np.median(vivid, axis=0)
    return np.median(lab[max(y - 2, 0):y + 3, max(x - 2, 0):x + 3].reshape(-1, 3), axis=0)


def _rail(y: int) -> str | None:
    pitch = y / RECT_PX + Y_MIN
    for name, row in (("T+", 0), ("T-", 1), ("B+", 16), ("B-", 17)):
        if abs(pitch - row) < 0.5:
            return name
    return None


def pair_wires(rect: np.ndarray, ends: list, temperature: float = 25.0) -> tuple[list[dict], list[dict]]:
    """Match wire ends by colour-path length through the image."""
    if len(ends) < 2:
        return [], []
    lab = cv2.cvtColor(rect, cv2.COLOR_BGR2LAB).astype(np.float32)
    height, width = lab.shape[:2]
    points = [np.clip(e[0], 0, (width - 1, height - 1)).astype(int) for e in ends]
    colors = [end_color(lab, x, y) for x, y in points]
    weight = np.array([0.6, 1.0, 1.0], np.float32)
    costs = np.full((len(ends), len(ends)), np.inf)
    for i, (x, y) in enumerate(points):
        mask = (np.linalg.norm((lab - colors[i]) * weight, axis=2) < 28).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        reach = np.zeros_like(mask)
        cv2.circle(reach, (int(x), int(y)), 4, 1, -1)
        reach &= mask
        pending = {j for j in range(len(ends)) if j != i}
        for step in range(1, 700):
            grown = cv2.dilate(reach, np.ones((3, 3), np.uint8)) & mask
            for j in list(pending):
                u, v = points[j]
                if grown[max(v - 4, 0):v + 5, max(u - 4, 0):u + 5].any():
                    costs[i, j] = step
                    pending.discard(j)
            if not pending or (step % 8 == 0 and np.array_equal(grown, reach)):
                break
            reach = grown
    for i, j in itertools.combinations(range(len(ends)), 2):
        cost = min(costs[i, j], costs[j, i])
        different = np.linalg.norm((colors[i] - colors[j]) * weight) > 30
        if not np.isfinite(cost):
            cost = 3 * np.linalg.norm(points[i] - points[j]) + 500
        if different:  # one wire has one colour, however close its ends look
            cost += 2000
        rails = {_rail(points[i][1]), _rail(points[j][1])}
        if None not in rails and {r[-1] for r in rails} == {"+", "-"}:
            cost += 200  # a jumper across the supply is possible, but unlikely
        costs[i, j] = costs[j, i] = cost
    g = nx.Graph()
    for i, j in itertools.combinations(range(len(ends)), 2):
        g.add_edge(i, j, weight=1e6 - costs[i, j])
    pairs = sorted(sorted(p) for p in nx.max_weight_matching(g, maxcardinality=True))
    wires = [{"kind": "wire", "ends": [ends[i][0], ends[j][0]], "score": min(ends[i][1], ends[j][1]),
              "values": {}, "flip": 0.0, "attrs": {}} for i, j in pairs]
    swaps = []
    for (m, (a, b)), (n, (c, d)) in itertools.combinations(enumerate(pairs), 2):
        best = costs[a, b] + costs[c, d]
        for alt, ends_swapped in ((costs[a, d] + costs[c, b], (1, 1)), (costs[a, c] + costs[b, d], (1, 0))):
            p = 1.0 / (1.0 + math.exp(min((alt - best) / temperature, 50)))
            if alt - best < 1500:  # colour-compatible: never rule the mix-up out
                swaps.append({"prob": float(min(max(p, SWAP_FLOOR), 0.5)),
                              "a": [m, ends_swapped[0]], "b": [n, ends_swapped[1]]})
    return wires, sorted(swaps, key=lambda s: -s["prob"])[:4]


def _align(a: dict, b: dict) -> tuple[float, bool]:
    """Mean terminal distance in pitches between two detections, and whether swapped."""
    d = lambda p, q: math.dist(to_pitch(p), to_pitch(q))
    straight = (d(a["ends"][0], b["ends"][0]) + d(a["ends"][1], b["ends"][1])) / 2
    crossed = (d(a["ends"][0], b["ends"][1]) + d(a["ends"][1], b["ends"][0])) / 2
    return (straight, False) if straight <= crossed else (crossed, True)


def fuse(views: list, calibration: dict = DEFAULT_CALIBRATION) -> Observation:
    """Combine detections: multiply the per-view hole probabilities (tempered,
    because views of one board do not make independent errors)."""
    base_index = max(range(len(views)), key=lambda i: sum(p["score"] for p in views[i][0]))
    tracks = [[(base_index, p, False)] for p in views[base_index][0]]
    for v, (parts, _) in enumerate(views):
        if v == base_index:
            continue
        candidates = sorted((_align(t[0][1], p)[0], i, j) for i, t in enumerate(tracks)
                            for j, p in enumerate(parts) if t[0][1]["kind"] == p["kind"])
        used_tracks, used = set(), set()
        for distance, i, j in candidates:
            if distance < 2.0 and i not in used_tracks and j not in used:
                tracks[i].append((v, parts[j], _align(tracks[i][0][1], parts[j])[1]))
                used_tracks.add(i)
                used.add(j)
        for j, p in enumerate(parts):
            # A part seen only in this view must not reuse ends already explained.
            taken = [to_pitch(e) for t in tracks if t[0][1]["kind"] == p["kind"] for e in t[0][1]["ends"]]
            if j not in used and p["score"] > 0.6 and all(
                    math.dist(to_pitch(e), other) > 1.0 for e in p["ends"] for other in taken):
                tracks.append([(v, p, False)])

    order = sorted(range(len(tracks)), key=lambda i: (tracks[i][0][1]["kind"], to_pitch(tracks[i][0][1]["ends"][0])[0]
                                                    + to_pitch(tracks[i][0][1]["ends"][1])[0]))
    names, counts, observed = {}, {}, []
    for i in order:
        track = tracks[i]
        kind = track[0][1]["kind"]
        counts[kind] = counts.get(kind, 0) + 1
        names[i] = f"{PREFIX[kind]}{counts[kind]}"
        sigma, outlier = calibration["sigma"][kind], calibration.get("outlier", 0.01)
        holes = []
        for t in (0, 1):
            logs: dict[str, float] = {}
            dists = [hole_distribution(to_pitch(p["ends"][1 - t if swapped else t]), sigma, outlier) for _, p, swapped in track]
            keys = set().union(*dists)
            power = 1.0 if len(dists) == 1 else 0.7
            for h in keys:
                logs[h] = power * sum(math.log(d.get(h, 1e-4)) for d in dists)
            top = max(logs.values())
            total = sum(math.exp(x - top) for x in logs.values())
            fused = {h: math.exp(x - top) / total for h, x in logs.items()}
            if len(dists) > 1:  # views share mistakes: re-apply the outlier floor
                centre = to_pitch(track[0][1]["ends"][t])
                floor = [h for h, _ in BOARD.nearest(*centre, k=6)]
                fused = {h: (1 - outlier) * fused.get(h, 0.0) + (outlier / 6 if h in floor else 0.0)
                         for h in set(fused) | set(floor)}
            holes.append(fused)
        values: dict[float, float] = {}
        with_values = [p["values"] for _, p, _ in track if p["values"]]
        if with_values:
            for value in set().union(*with_values):
                values[value] = math.prod(d.get(value, 1e-4) for d in with_values) ** (1 / len(with_values))
            total = sum(values.values())
            values = {k: v / total for k, v in values.items()}
        flip, reversed_ends = 0.0, False
        if kind == "led":
            probs = [min(max((1 - p["flip"]) if swapped else p["flip"], 1e-3), 1 - 1e-3) for _, p, swapped in track]
            odds = sum(math.log(p / (1 - p)) for p in probs) / len(probs)
            flip = 1 / (1 + math.exp(-odds))
            if flip > 0.5:
                holes, flip, reversed_ends = holes[::-1], 1 - flip, True
        attrs = dict(track[0][1]["attrs"])
        attrs["score"] = float(max(p["score"] for _, p, _ in track))
        attrs["views"] = len({v for v, _, _ in track})
        attrs["photo"] = {str(v): (p["photo"][::-1] if swapped else p["photo"]) for v, p, swapped in track if "photo" in p}
        if reversed_ends:
            attrs["photo"] = {v: points[::-1] for v, points in attrs["photo"].items()}
        observed.append(ObservedPart(names[i], kind, holes, values, flip, attrs))

    swaps = []
    wire_positions = [i for i, p in enumerate(views[base_index][0]) if p["kind"] == "wire"]
    for swap in views[base_index][1]:
        (m, ea), (n, eb) = swap["a"], swap["b"]
        swaps.append({"prob": swap["prob"], "a": [names[wire_positions[m]], ea], "b": [names[wire_positions[n]], eb]})
    return Observation(observed, swaps)
