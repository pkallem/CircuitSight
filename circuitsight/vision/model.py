"""Networks: a keypoint detector on the top view and a part-crop classifier."""
from __future__ import annotations

import torch
from torch import nn

TERMINAL_KINDS = ("resistor", "led", "capacitor", "wire")
CENTRE_KINDS = ("resistor", "led", "capacitor")
STRIDE = 4  # output cell size in rectified pixels
OFFSET_SCALE = 8.0  # cells


def block(i: int, o: int, stride: int = 1) -> nn.Sequential:
    return nn.Sequential(nn.Conv2d(i, o, 3, stride, 1, bias=False), nn.BatchNorm2d(o), nn.SiLU())


class Detector(nn.Module):
    """Outputs: terminal heatmaps (4), centre heatmaps (3), sub-cell offset (2),
    centre-to-terminal vectors (4), all at 1/4 resolution."""

    def __init__(self, width: int = 32):
        super().__init__()
        w = width
        self.stem = nn.Sequential(block(3, w, 2), block(w, w), block(w, 2 * w, 2), block(2 * w, 2 * w))
        self.down1 = nn.Sequential(block(2 * w, 3 * w, 2), block(3 * w, 3 * w))
        self.down2 = nn.Sequential(block(3 * w, 4 * w, 2), block(4 * w, 4 * w), block(4 * w, 4 * w))
        self.up1 = block(4 * w + 3 * w, 3 * w)
        self.up0 = block(3 * w + 2 * w, 2 * w)
        self.head = nn.Sequential(block(2 * w, 2 * w), nn.Conv2d(2 * w, 13, 1))
        nn.init.constant_(self.head[-1].bias[:7], -4.6)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        a = self.stem(x)
        b = self.down1(a)
        c = self.down2(b)
        up = lambda t: nn.functional.interpolate(t, scale_factor=2, mode="nearest")
        b = self.up1(torch.cat([up(c), b], 1))
        a = self.up0(torch.cat([up(b), a], 1))
        return self.head(a)


class PartClassifier(nn.Module):
    """Resistor colour-band digits (two digits, multiplier) and part orientation
    (which end is the first band, or the cathode)."""

    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(block(3, 32), nn.MaxPool2d(2), block(32, 64), nn.MaxPool2d(2),
                                  block(64, 96), nn.MaxPool2d((2, 1)), block(96, 96), nn.Flatten(),
                                  nn.Linear(96 * 4 * 16, 256), nn.SiLU(), nn.Dropout(0.1))
        self.head = nn.Linear(256, 32)

    def forward(self, x):
        out = self.head(self.body(x))
        return out[:, :10], out[:, 10:20], out[:, 20:30], out[:, 30:32]


def normalise(images: torch.Tensor) -> torch.Tensor:
    """uint8 NHWC (BGR) -> float NCHW in [-1, 1]."""
    return images.permute(0, 3, 1, 2).float() / 127.5 - 1.0


def best_device() -> str:
    if torch.backends.mps.is_available():
        return "mps"
    return "cuda" if torch.cuda.is_available() else "cpu"
