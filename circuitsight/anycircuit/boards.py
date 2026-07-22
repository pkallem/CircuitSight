"""Microcontroller board profiles: pins, voltages and limits (data/boards.json, with sources)."""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
BOARDS: dict[str, dict] = json.loads((DATA / "boards.json").read_text())
RAILS = {"5V": 5.0, "VBUS": 5.0, "VU": 5.0, "VUSB": 5.0, "3V3": 3.3}


def is_board(part_type: str) -> bool:
    return part_type in BOARDS


def pin(part_type: str, label: str) -> str:
    """Whatever someone calls a pin ('GPIO5', 'pin 13', '~D9') -> the label on this board."""
    board = BOARDS[part_type]
    text = str(label).strip().replace(" ", "").lstrip("~")
    by_upper = {p.upper(): p for p in board["pins"]}
    upper = text.upper()
    if upper in by_upper:
        return by_upper[upper]
    if upper.startswith("GND"):
        return "GND"
    if upper in ("3.3V", "+3V3", "+3.3V"):
        return "3V3"
    if upper == "+5V":
        return "5V"
    if m := re.fullmatch(r"(GPIO|IO|PIN|D|P)?(\d{1,2})(?:/\w+)?", upper):
        prefix, n = m[1], str(int(m[2]))
        if prefix in ("GPIO", "IO"):
            return board["code"].get(n, upper)
        for candidate in (f"D{n}", n, f"GP{n}"):
            if candidate in by_upper:
                return by_upper[candidate]
    return upper


def facts(part_type: str) -> str:
    """The profile in a few lines, for an agent's prompt."""
    b = BOARDS[part_type]
    lines = [f"{b['name']} ({part_type}): {b['logic']} V logic, {'5 V tolerant inputs' if b['tolerant5'] else 'NOT 5 V tolerant'}, "
             f"keep each pin under {b['ma'][0]} mA.",
             f"Signal pins: {', '.join(b['signals'])}", f"Analog inputs: {', '.join(b['analog'])}",
             f"PWM: {', '.join(b['pwm'])}", f"I2C: SDA {b['i2c'].get('sda')}, SCL {b['i2c'].get('scl')}"]
    if b["input_only"]:
        lines.append(f"Input only: {', '.join(b['input_only'])}")
    if b["caution"]:
        lines.append("Use with care: " + "; ".join(f"{k} ({v})" for k, v in b["caution"].items()))
    return "\n".join(lines)
