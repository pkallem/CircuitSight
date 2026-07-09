"""Parts list, KiCad netlist and a printable build sheet for a bench design."""
from __future__ import annotations

from collections import Counter

from ..anycircuit import design as D
from ..anycircuit.boards import BOARDS

NICE = {"arduino_uno": "Arduino Uno", "arduino_nano": "Arduino Nano", "hc_sr04_ultrasonic": "Ultrasonic sensor",
        "i2c_module": "I2C module", "spi_display": "SPI display", "led": "LED", "resistor": "Resistor"}


def bom(design: dict) -> list[dict]:
    counts: Counter = Counter()
    refs: dict = {}
    for p in design["parts"]:
        passive = p["type"] in ("resistor", "ceramic_capacitor", "electrolytic_capacitor", "led", "diode")
        name = (BOARDS.get(p["type"]) or {}).get("name") or NICE.get(p["type"]) or D.LIBRARY[p["type"]].get("name") or p["type"].replace("_", " ").capitalize()
        line = (name if passive or p["type"] in BOARDS else p.get("name") or name, p.get("value") or "")
        counts[line] += 1
        refs.setdefault(line, []).append(p["id"])
    return [{"part": part, "value": value, "qty": n, "refs": refs[part, value]} for (part, value), n in sorted(counts.items())]


def _q(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def kicad(design: dict) -> str:
    comps = "\n".join(f"    (comp (ref {_q(p['id'])}) (value {_q(p.get('value') or p.get('name') or p['type'])}))"
                      for p in design["parts"])
    nets = "\n".join(
        f"    (net (code {_q(i)}) (name {_q(f'N{i}')})\n" + "\n".join(
            f"      (node (ref {_q(part)}) (pin {_q(pin)}))" for part, pin in net) + ")"
        for i, net in enumerate(D.nets(design), 1))
    return f'(export (version "E")\n  (components\n{comps})\n  (nets\n{nets}))\n'


def sheet(project: dict, design: dict) -> str:
    lines = [f"# {project['name']}", "", project.get("objective") or "", "", "## Parts"]
    lines += [f"- {r['qty']} x {r['part']} {r['value']}".rstrip() + f" ({', '.join(r['refs'])})" for r in bom(design)]
    lines += ["", "## Connections", "", "| From | To | Status |", "|---|---|---|"]
    lines += [f"| {w['a']['part']}.{w['a']['pin']} | {w['b']['part']}.{w['b']['pin']} | {w['status']} |"
              for w in design["wires"] if w["status"] != "rejected" and not (w.get("alternative") and w["status"] != "confirmed")]
    findings = D.check(design)
    if findings:
        lines += ["", "## Open warnings"] + [f"- {f['message']}" for f in findings]
    return "\n".join(lines) + "\n"
