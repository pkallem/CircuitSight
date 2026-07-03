"""A circuit as parts with named pins, and everything that can be checked without a model.

Statuses of a connection, weakest first:
  rejected   you checked it and it is not there
  guessed    the reader said it could not actually see it
  disputed   only one of two independent reads found it
  single     only one read was made
  agreed     both reads found it (the same model can repeat its own mistake)
  confirmed  you checked it on the board
  proposed   part of a change you accepted from an agent, not built or checked yet
A model never produces "confirmed".
"""
from __future__ import annotations

import itertools
import json
import re

from . import boards as B

# pins, power pins (supply, ground), whether pin order is irrelevant
LIBRARY: dict[str, dict] = {
    **{name: {"pins": profile["pins"], "name": profile["name"], "category": "board"} for name, profile in B.BOARDS.items()},
    "hc_sr04_ultrasonic": {"pins": ["VCC", "TRIG", "ECHO", "GND"], "power": ("VCC", "GND")},
    "i2c_module": {"pins": ["VCC", "GND", "SDA", "SCL"], "power": ("VCC", "GND")},
    "analog_sensor_module": {"pins": ["VCC", "GND", "AO", "DO"], "power": ("VCC", "GND")},
    "spi_display": {"pins": ["VCC", "GND", "CS", "RESET", "DC", "MOSI", "SCK", "LED", "MISO"], "power": ("VCC", "GND")},
    "servo": {"pins": ["VCC", "GND", "SIG"], "power": ("VCC", "GND")},
    "resistor": {"pins": ["1", "2"], "symmetric": True},
    "ceramic_capacitor": {"pins": ["1", "2"], "symmetric": True},
    "electrolytic_capacitor": {"pins": ["+", "-"]},
    "led": {"pins": ["A", "K"]},
    "diode": {"pins": ["A", "K"]},
    "photodiode": {"pins": ["A", "K"]},
    "photoresistor": {"pins": ["1", "2"], "symmetric": True},
    "potentiometer": {"pins": ["1", "W", "2"]},
    "pushbutton": {"pins": ["1", "2"], "symmetric": True},
    "piezo": {"pins": ["+", "-"]},
    "transistor": {"pins": ["B", "C", "E", "G", "D", "S"]},
    "battery": {"pins": ["+", "-"], "source": True},
    "other": {"pins": []},          # any pin names; used for ICs and unrecognised modules
}
# Parts found in common starter kits (researched; see data/parts.json).
for _name, _part in json.loads((B.DATA / "parts.json").read_text()).items():
    LIBRARY.setdefault(_name, {**_part, "power": tuple(_part.get("power", ()))})
for _name, _label in {"hc_sr04_ultrasonic": "HC-SR04 ultrasonic sensor", "i2c_module": "I2C module", "spi_display": "SPI display",
                      "analog_sensor_module": "Analog sensor module", "led": "LED", "servo": "Servo", "resistor": "Resistor"}.items():
    LIBRARY[_name]["name"] = _label
ALIASES = {"3.3V": "3V3", "GND1": "GND", "GND2": "GND", "GND3": "GND", "ANODE": "A", "CATHODE": "K"}


def pin_name(part_type: str, pin: str) -> str:
    if B.is_board(part_type):
        return B.pin(part_type, pin)
    p = str(pin).strip().upper().replace(" ", "")
    return p if p in LIBRARY.get(part_type, {}).get("pins", ()) else ALIASES.get(p, p)


def normalise(design: dict) -> dict:
    """Canonical ids, types and pin names; drops nothing that the reader claimed."""
    parts = []
    for p in design.get("parts", []):
        kind = p.get("type") if p.get("type") in LIBRARY else "other"
        parts.append({**p, "id": str(p["id"]), "type": kind})
    types = {p["id"]: p["type"] for p in parts}
    wires = []
    for w in design.get("wires", []):
        ends = [{"part": str(w[k]["part"]), "pin": pin_name(types.get(str(w[k]["part"]), "other"), w[k]["pin"])}
                for k in ("a", "b")]
        wires.append({**w, "a": ends[0], "b": ends[1]})
    return {**design, "parts": parts, "wires": wires}


def key(end: dict) -> tuple[str, str]:
    return end["part"], end["pin"]


def nets(design: dict, wires: list | None = None) -> list[list[tuple[str, str]]]:
    parent: dict = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for w in design["wires"] if wires is None else wires:
        if w.get("status") != "rejected" and not (w.get("alternative") and w.get("status") != "confirmed"):
            parent[find(key(w["a"]))] = find(key(w["b"]))
    groups: dict = {}
    for x in list(parent):
        groups.setdefault(find(x), []).append(x)
    return sorted(sorted(g) for g in groups.values() if len(g) > 1)


def _rails(group, parts: dict) -> set:
    """Which supplies and grounds of a controller board are on this net."""
    out = set()
    for pid, pin in group:
        if pid in parts and B.is_board(parts[pid]["type"]):
            if pin in ("GND", "VIN", "RAW"):
                out.add(pin)
            elif pin in B.RAILS:
                out.add("5V" if B.RAILS[pin] == 5 else "3V3")
    return out


def check(design: dict) -> list[dict]:
    """Electrical and consistency rules. Errors mean the reading (or the circuit) is wrong."""
    parts = {p["id"]: p for p in design["parts"]}
    out: list[dict] = []

    def add(severity, message, *ids):
        out.append({"severity": severity, "message": message, "parts": list(ids)})

    for w in design["wires"]:
        for end in (w["a"], w["b"]):
            part = parts.get(end["part"])
            if part is None:
                add("error", f"Wire refers to an unknown part {end['part']}")
            elif part["type"] != "other" and end["pin"] not in LIBRARY[part["type"]]["pins"]:
                add("error", f"{part['id']} ({part['type']}) has no pin {end['pin']}", part["id"])

    buttons = [p for p in parts.values() if p["type"] == "pushbutton"]
    if buttons:  # does pressing a button short a supply?
        pressed = {"parts": design["parts"], "wires": design["wires"] + [
            {"a": {"part": p["id"], "pin": "1"}, "b": {"part": p["id"], "pin": "2"}, "status": "confirmed"} for p in buttons]}
        for group in nets(pressed):
            rails = _rails(group, parts)
            already = any(rails <= _rails(g, parts) for g in nets(design))
            if "GND" in rails and len(rails) > 1 and not already:
                add("error", f"Pressing a button would short {' and '.join(sorted(rails))}: a supply short",
                    *[p["id"] for p in buttons])

    groups = nets(design)
    net_of = {t: i for i, g in enumerate(groups) for t in g}
    boards = [p for p in parts.values() if B.is_board(p["type"])]
    for i, group in enumerate(groups):
        rails = _rails(group, parts)
        if "GND" in rails and len(rails) > 1:
            add("error", f"{' and '.join(sorted(rails))} are on one net: a supply short")
        elif len(rails - {"GND"}) > 1:
            add("error", f"Different supplies are tied together: {', '.join(sorted(rails))}")
        signals = [f"{pid}.{pin}" for pid, pin in group
                   if pid in parts and B.is_board(parts[pid]["type"]) and pin in B.BOARDS[parts[pid]["type"]]["signals"]
                   and pin not in ("SDA", "SCL")]
        if len(signals) > 1:
            add("warning", f"Two controller pins share a net ({', '.join(signals)}); if both drive it they can be damaged")

    for p in parts.values():
        info = LIBRARY[p["type"]]
        used = {pin for pid, pin in net_of if pid == p["id"]}
        if p["type"] != "other" and not used:
            add("warning", f"{p['id']} ({p.get('name', p['type'])}) has no connections", p["id"])
            continue
        for pin in info.get("power", ()):
            if pin not in used:
                add("warning", f"{p['id']}.{pin} is not connected, so the module would not be powered", p["id"])
        if info.get("symmetric") or p["type"] in ("led", "diode", "piezo", "electrolytic_capacitor"):
            a, b = info["pins"][:2]
            if len(used) < 2:
                add("warning", f"{p['id']} has only one connected lead", p["id"])
            elif net_of.get((p["id"], a)) == net_of.get((p["id"], b)) and p["type"] != "pushbutton":
                add("error", f"Both leads of {p['id']} are on one net, so it does nothing", p["id"])
    resistor_nets = {net_of.get((p["id"], pin)) for p in parts.values() if p["type"] == "resistor" for pin in ("1", "2")}
    for p in parts.values():
        if p["type"] == "led" and {(p["id"], "A"), (p["id"], "K")} <= set(net_of):
            if not {net_of[p["id"], "A"], net_of[p["id"], "K"]} & resistor_nets:
                add("warning", f"No series resistor found for {p['id']}", p["id"])
    if boards and not any(any(pid == b["id"] and pin == "GND" for pid, pin in net_of) for b in boards):
        add("warning", "Nothing is connected to the controller's GND; a working circuit almost always uses it")
    return out


# ---------------------------------------------------------------------------
def _terminal(design_types: dict, rename: dict, t: tuple) -> tuple:
    pid, pin = t
    kind = design_types.get(pid, "other")
    return rename.get(pid, f"?{pid}"), "*" if LIBRARY[kind].get("symmetric") else pin


def _pairs(design: dict, rename: dict) -> set:
    types = {p["id"]: p["type"] for p in design["parts"]}
    return {tuple(sorted((_terminal(types, rename, a), _terminal(types, rename, b))))
            for g in nets(design) for a, b in itertools.combinations(g, 2)}


def align(a: dict, b: dict) -> dict:
    """Match the part ids of read b to read a: same type, most shared connections."""
    rename = {p["id"]: p["id"] for p in a["parts"]}
    target = _pairs(a, rename)
    mapping: dict = {}
    types = sorted({p["type"] for p in b["parts"]}, key=lambda t: sum(p["type"] == t for p in b["parts"]))
    for _ in range(3):
        for kind in types:
            mine = [p["id"] for p in b["parts"] if p["type"] == kind]
            theirs = [p["id"] for p in a["parts"] if p["type"] == kind]
            slots = theirs + [None] * max(0, len(mine) - len(theirs))
            if len(slots) > 7:
                mapping.update({m: t for m, t in zip(mine, slots) if t})
                continue
            def score(choice):
                trial = {**mapping, **{m: t for m, t in zip(mine, choice) if t}}
                for m, t in zip(mine, choice):
                    if not t:
                        trial.pop(m, None)
                return len(_pairs(b, trial) & target), sum(t is not None for t in choice)
            best = max(itertools.permutations(slots, len(mine)), key=score)
            for m, t in zip(mine, best):
                mapping.pop(m, None)
                if t:
                    mapping[m] = t
    return mapping


def merge(a: dict, b: dict | None) -> dict:
    """Read a, with each wire marked by whether an independent read b supports it.

    Wires only b reported are added as disputed; those that contradict a are flagged
    "alternative" and stay out of the netlist unless confirmed."""
    a = normalise(a)
    if b is None:
        for w in a["wires"]:
            w["status"] = "guessed" if w.get("how") == "guessed" else "single"
        return a
    b = normalise(b)
    mapping = align(a, b)
    types_a = {p["id"]: p["type"] for p in a["parts"]}
    types_b = {p["id"]: p["type"] for p in b["parts"]}
    identity = {p["id"]: p["id"] for p in a["parts"]}
    pairs_b, pairs_a = _pairs(b, mapping), _pairs(a, identity)
    for w in a["wires"]:
        pair = tuple(sorted(_terminal(types_a, identity, key(w[e])) for e in ("a", "b")))
        w["status"] = "guessed" if w.get("how") == "guessed" else "agreed" if pair in pairs_b else "disputed"
    # connections only the second read saw are kept, as disputed, so they can be checked
    back = {t: m for m, t in mapping.items()}
    extra_parts = {p["id"]: p for p in b["parts"] if p["id"] not in mapping}
    taken = set(types_a)
    new_id = {}
    for pid, p in extra_parts.items():
        nid = pid
        while nid in taken:
            nid += "'"
        taken.add(nid)
        new_id[pid] = nid
    rename = {**mapping, **new_id}
    added = []
    wired = {key(w[e]) for w in a["wires"] for e in ("a", "b")}
    for w in b["wires"]:
        pair = tuple(sorted(_terminal(types_b, mapping, key(w[e])) for e in ("a", "b")))
        if pair not in pairs_a and all(w[e]["part"] in rename for e in ("a", "b")):
            new = {**w, "status": "disputed",
                   "a": {**w["a"], "part": rename[w["a"]["part"]]},
                   "b": {**w["b"], "part": rename[w["b"]["part"]]}}
            # A claim about a pin the first read wired elsewhere contradicts it: keep it
            # as an alternative to check, out of the netlist, instead of joining both.
            new["alternative"] = any(key(new[e]) in wired and not new[e]["pin"] in ("GND", "5V", "3V3")
                                     for e in ("a", "b"))
            added.append(new)
    used = {w[e]["part"] for w in added for e in ("a", "b")}
    a["parts"] += [{**p, "id": new_id[pid], "certainty": "low"} for pid, p in extra_parts.items() if new_id[pid] in used]
    a["wires"] += added
    a["second_read_unmatched_parts"] = len(extra_parts)
    a["first_read_unmatched_parts"] = len([p for p in a["parts"] if p["id"] in types_a and p["id"] not in back])
    return a


def apply_check(design: dict, index: int, connected: bool) -> dict:
    """Record what you found on the board for wire `index`."""
    design["wires"][index]["status"] = "confirmed" if connected else "rejected"
    return design


def questions(design: dict, limit: int = 6) -> list[dict]:
    """What to check next: the connections whose answer is least settled and matters most."""
    parts = {p["id"]: p for p in design["parts"]}
    flagged = {pid for f in check(design) if f["severity"] == "error" for pid in f["parts"]}
    # "proposed" wires are not built yet, so there is nothing to meter.
    weight = {"disputed": 3.0, "guessed": 2.5, "single": 1.5, "agreed": 0.5}
    scored = []
    for i, w in enumerate(design["wires"]):
        if w["status"] not in weight:
            continue
        ends = [w["a"], w["b"]]
        power = any(e["pin"] in ("5V", "3V3", "GND", "VCC", "VIN") for e in ends)
        score = weight[w["status"]] + power * 0.3 + any(e["part"] in flagged for e in ends) * 1.0
        names = [f"{parts.get(e['part'], {}).get('name', e['part'])} pin {e['pin']}" for e in ends]
        scored.append((score, i, f"With power off, is there continuity between {names[0]} and {names[1]}?"))
    return [{"wire": i, "question": q, "status": design["wires"][i]["status"]}
            for _, i, q in sorted(scored, key=lambda s: -s[0])[:limit]]
