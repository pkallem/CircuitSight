"""Synthetic breadboard photographs with exact ground truth.

These are renderings, not photographs. They model perspective, lighting, noise,
blur, lead height parallax, crossing wires and foreign occluders, but not the
full appearance variation of real hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..board import Board, X_MAX, X_MIN, Y_MAX, Y_MIN
from ..circuit import Circuit

BOARD = Board()
PX = 24  # render resolution, pixels per hole pitch
RECT_PX = 16  # rectified resolution used by the detector
RECT_W, RECT_H = int((X_MAX - X_MIN) * RECT_PX), int((Y_MAX - Y_MIN) * RECT_PX)
DIGIT_BGR = [(20, 20, 20), (30, 60, 110), (30, 30, 210), (0, 120, 250), (0, 230, 250),
             (40, 160, 40), (220, 90, 30), (200, 40, 150), (130, 130, 130), (245, 245, 245)]
WIRE_BGR = {"red": (40, 40, 210), "black": (35, 35, 35), "yellow": (20, 215, 240),
            "green": (60, 150, 40), "blue": (200, 100, 30), "orange": (20, 130, 250),
            "white": (235, 235, 235)}
LED_BGR = {"red": (50, 40, 230), "green": (60, 210, 60), "yellow": (30, 220, 250), "blue": (240, 140, 40)}


@dataclass
class Conditions:
    tilt: float = 0.06        # corner jitter as a fraction of board width
    brightness: float = 1.0
    gradient: float = 0.25    # strength of directional lighting
    noise: float = 4.0
    blur: float = 0.6
    parallax: float = 0.45    # max apparent lead displacement, pitches
    occluders: int = 0


@dataclass
class Scene:
    """Geometry shared by every photograph of one physical board."""
    circuit: Circuit
    heights: dict = field(default_factory=dict)
    bends: dict = field(default_factory=dict)

    @classmethod
    def make(cls, circuit: Circuit, rng: np.random.Generator) -> "Scene":
        heights = {(c.id, t): float(rng.uniform(0.2, 1.0)) for c in circuit.components for t in (0, 1)}
        bends = {c.id: (float(rng.uniform(-3, 3)), float(rng.choice([-1, 1]) * rng.uniform(1.0, 4.0)))
                 for c in circuit.components if c.kind == "wire"}
        colors = [k for k in WIRE_BGR if k != "white"]
        for c in circuit.components:
            if c.kind == "wire" and ("color" not in c.attrs or rng.random() < 0.5):
                c.attrs["color"] = str(rng.choice(colors))
        return cls(circuit, heights, bends)


def resistor_digits(value: float) -> tuple[int, int, int]:
    exponent = int(np.floor(np.log10(value))) - 1
    mantissa = int(round(value / 10 ** exponent))
    if mantissa >= 100:
        mantissa, exponent = mantissa // 10, exponent + 1
    return mantissa // 10, mantissa % 10, max(exponent, 0)


def _px(x: float, y: float) -> tuple[int, int]:
    return int(round((x - X_MIN) * PX)), int(round((y - Y_MIN) * PX))


def _board_image(rng) -> np.ndarray:
    w, h = int((X_MAX - X_MIN) * PX), int((Y_MAX - Y_MIN) * PX)
    shade = int(rng.integers(212, 238))
    img = np.full((h, w, 3), (shade - 6, shade, shade + 2), np.uint8)
    for y0 in (0, 16):
        cv2.line(img, _px(1.5, y0 - 0.75), _px(62.5, y0 - 0.75), (50, 50, 205), 3)
        cv2.line(img, _px(1.5, y0 + 1.75), _px(62.5, y0 + 1.75), (200, 90, 40), 3)
    cv2.rectangle(img, _px(0.2, 8.1), _px(63.8, 8.9), (shade - 45,) * 3, -1)
    for x, y in BOARD.holes.values():
        cx, cy = _px(x, y)
        cv2.rectangle(img, (cx - 4, cy - 4), (cx + 4, cy + 4), (70, 70, 70), -1)
    for col in (1, *range(5, 61, 5)):
        for y in (2.3, 14.8):
            cv2.putText(img, str(col), _px(col - 0.3, y), cv2.FONT_HERSHEY_PLAIN, 0.8, (90, 90, 90), 1)
    return img


def _lead(img, a, b) -> None:
    cv2.line(img, a, b, (150, 150, 155), 3, cv2.LINE_AA)
    cv2.circle(img, a, 4, (175, 175, 185), -1, cv2.LINE_AA)


def _draw_two_lead(img, c, a, b, rng) -> None:
    pa, pb = np.array(a, float), np.array(b, float)
    mid = (pa + pb) / 2
    axis = pb - pa
    length = np.linalg.norm(axis) or 1.0
    u = axis / length
    n = np.array([-u[1], u[0]])
    point = lambda along, across: (mid + u * along + n * across).astype(int)
    _lead(img, tuple(pa.astype(int)), tuple(mid.astype(int)))
    _lead(img, tuple(pb.astype(int)), tuple(mid.astype(int)))
    if c.kind == "resistor":
        half, wide = min(max(length * 0.3, 0.8 * PX), 1.4 * PX), 0.42 * PX
        body = np.array([point(-half, -wide), point(half, -wide), point(half, wide), point(-half, wide)])
        tan = (135, 185, 215) if rng.random() < 0.7 else (200, 175, 110)
        cv2.fillConvexPoly(img, body, tan, cv2.LINE_AA)
        d1, d2, mult = resistor_digits(c.value)
        for offset, color in ((-0.68, DIGIT_BGR[d1]), (-0.36, DIGIT_BGR[d2]),
                              (-0.04, DIGIT_BGR[mult]), (0.68, (60, 165, 200))):
            cv2.line(img, tuple(point(offset * half, -wide)), tuple(point(offset * half, wide)), color, max(4, int(half * 0.2)))
    elif c.kind == "led":
        radius = 0.85 * PX
        color = LED_BGR[c.attrs.get("color", "red")]
        angles = np.linspace(0, 2 * np.pi, 40)
        ring = []
        for t in angles:  # the rim is flattened on the cathode (b) side
            along = min(np.cos(t) * radius, radius * 0.6)
            ring.append(point(along, np.sin(t) * radius))
        cv2.fillPoly(img, [np.array(ring)], color, cv2.LINE_AA)
        cv2.polylines(img, [np.array(ring)], True, tuple(int(v * 0.55) for v in color), 2, cv2.LINE_AA)
        cv2.circle(img, tuple(point(-radius * 0.3, -radius * 0.25)), int(radius * 0.22), (250, 250, 250), -1, cv2.LINE_AA)
        cv2.line(img, tuple(point(radius * 0.6, -radius * 0.65)), tuple(point(radius * 0.6, radius * 0.65)), (40, 40, 40), 3)
    else:  # ceramic disc capacitor
        angle = np.degrees(np.arctan2(u[1], u[0]))
        cv2.ellipse(img, tuple(mid.astype(int)), (int(0.9 * PX), int(0.55 * PX)), angle, 0, 360, (30, 120, 215), -1, cv2.LINE_AA)
        cv2.ellipse(img, tuple(mid.astype(int)), (int(0.9 * PX), int(0.55 * PX)), angle, 0, 360, (20, 80, 150), 2, cv2.LINE_AA)
        cv2.putText(img, "104", tuple((mid - (11, -4)).astype(int)), cv2.FONT_HERSHEY_PLAIN, 0.8, (30, 30, 60), 1)


def _draw_wire(img, color, a, b, bend) -> None:
    a, b = np.array(a, float), np.array(b, float)
    control = (a + b) / 2 + np.array(bend) * PX
    t = np.linspace(0, 1, 60)[:, None]
    path = ((1 - t) ** 2 * a + 2 * (1 - t) * t * control + t ** 2 * b).astype(np.int32)
    bgr = WIRE_BGR[color]
    cv2.polylines(img, [path], False, tuple(int(v * 0.65) for v in bgr), 11, cv2.LINE_AA)
    cv2.polylines(img, [path], False, bgr, 7, cv2.LINE_AA)
    for end in (a, b):
        x, y = end.astype(int)
        cv2.rectangle(img, (x - 8, y - 8), (x + 8, y + 8), (30, 30, 30), -1)
        cv2.circle(img, (x, y), 5, bgr, -1, cv2.LINE_AA)


def render(scene: Scene, rng: np.random.Generator, cond: Conditions | None = None,
           size: tuple[int, int] = (1600, 1000)) -> tuple[np.ndarray, dict]:
    """One photograph. Truth holds board corners and terminal pixel positions."""
    cond = cond or Conditions()
    img = _board_image(rng)
    view = rng.normal(0, 1, 2)
    view = view / np.linalg.norm(view) * rng.uniform(0.2, 1.0) * cond.parallax
    apparent = {}
    for c in scene.circuit.components:
        for t, hole in enumerate(c.pins):
            x, y = BOARD.xy(hole)
            h = scene.heights[(c.id, t)]
            apparent[(c.id, t)] = (x + view[0] * h, y + view[1] * h)
    order = sorted(scene.circuit.components, key=lambda c: c.kind == "wire")
    for c in order:
        a, b = (_px(*apparent[(c.id, t)]) for t in (0, 1))
        if c.kind == "wire":
            _draw_wire(img, c.attrs["color"], a, b, scene.bends[c.id])
        else:
            _draw_two_lead(img, c, a, b, rng)
    for _ in range(cond.occluders):
        target = list(apparent.values())[int(rng.integers(len(apparent)))]
        centre = np.array(_px(*target), float) + rng.normal(0, 0.7 * PX, 2)
        axes = (int(rng.uniform(0.5, 1.3) * PX), int(rng.uniform(0.3, 0.9) * PX))
        cv2.ellipse(img, tuple(centre.astype(int)), axes, float(rng.uniform(0, 180)), 0, 360,
                    tuple(int(v) for v in rng.integers(20, 110, 3)), -1, cv2.LINE_AA)

    width, height = size
    bh, bw = img.shape[:2]
    scale = 0.9 * width / bw
    w, h = bw * scale, bh * scale
    base = np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    angle = rng.uniform(-0.06, 0.06)
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    corners = (base @ rot.T + (width / 2, height / 2) + rng.uniform(-1, 1, (4, 2)) * cond.tilt * w * 0.5).astype(np.float32)
    source = np.array([[0, 0], [bw, 0], [bw, bh], [0, bh]], np.float32)
    matrix = cv2.getPerspectiveTransform(source, corners)

    background = np.empty((height, width, 3), np.float32)
    background[:] = rng.uniform(30, 120, 3)
    background += cv2.resize(rng.normal(0, 14, (height // 20, width // 20, 1)).astype(np.float32), size)[..., None]
    warped = cv2.warpPerspective(img, matrix, size, flags=cv2.INTER_LINEAR)
    mask = cv2.warpPerspective(np.full((bh, bw), 255, np.uint8), matrix, size)
    out = np.where(mask[..., None] > 127, warped.astype(np.float32), background)
    direction = rng.uniform(0, 2 * np.pi)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    ramp = (xx / width - 0.5) * np.cos(direction) + (yy / height - 0.5) * np.sin(direction)
    out *= cond.brightness * (1 + cond.gradient * ramp)[..., None]
    out *= rng.uniform(0.93, 1.07, 3)  # colour cast
    if cond.blur > 0:
        out = cv2.GaussianBlur(out, (0, 0), cond.blur)
    out += rng.normal(0, cond.noise, out.shape)
    photo = np.clip(out, 0, 255).astype(np.uint8)

    def project(x, y):
        p = cv2.perspectiveTransform(np.array([[_px(x, y)]], np.float32), matrix)[0, 0]
        return [float(p[0]), float(p[1])]

    truth = {"corners": corners.tolist(),
             "terminals": {f"{cid}:{t}": project(*xy) for (cid, t), xy in apparent.items()},
             "holes": {f"{c.id}:{t}": project(*BOARD.xy(h)) for c in scene.circuit.components for t, h in enumerate(c.pins)}}
    return photo, truth
