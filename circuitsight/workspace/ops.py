"""Design changes as data.

Agents never edit a design. They propose operations; this module applies them to a copy,
re-runs the electrical checks and reports what the change would fix or break.
"""
from __future__ import annotations

import copy
import re

from ..anycircuit import design as D
from .analysis import full_check

OPS = ("add_part", "remove_part", "update_part", "connect", "detach")
FIELDS = ("op", "id", "type", "name", "value", "a_part", "a_pin", "b_part", "b_pin")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_']{0,15}")
_RANK = {s: i for i, s in enumerate(("guessed", "disputed", "single", "proposed", "agreed", "confirmed"))}


class BadOperation(ValueError):
    pass


def empty() -> dict:
    return {"parts": [], "wires": [], "summary": "", "could_not_see": [], "photo_advice": []}


def _end(design: dict, part: str, pin: str) -> dict:
    types = {p["id"]: p["type"] for p in design["parts"]}
    if part not in types:
        raise BadOperation(f"there is no part {part}")
    name = D.pin_name(types[part], pin)
    if not name or len(name) > 24:
        raise BadOperation(f"bad pin name on {part}")
    if types[part] != "other" and name not in D.LIBRARY[types[part]]["pins"]:
        raise BadOperation(f"{part} has no pin {pin}")
    return {"part": part, "pin": name}


def _detach(design: dict, terminal: tuple) -> None:
    """Take one pin off its net while everything else on that net stays connected."""
    group = next((g for g in D.nets(design) if terminal in g), None)
    if group is None:
        raise BadOperation(f"{terminal[0]}.{terminal[1]} is not connected")
    members = set(group)
    inside = [w for w in design["wires"] if D.key(w["a"]) in members and D.key(w["b"]) in members
              and w.get("status") != "rejected"]
    weakest = min((w.get("status", "single") for w in inside), key=lambda s: _RANK.get(s, 0))
    kept = [w for w in inside if terminal not in (D.key(w["a"]), D.key(w["b"]))]
    design["wires"] = [w for w in design["wires"] if w not in inside] + kept
    rest = [t for t in group if t != terminal]
    for left, right in zip(rest, rest[1:]):
        if not any({left, right} <= set(g) for g in D.nets(design)):
            design["wires"].append({"a": {"part": left[0], "pin": left[1]}, "b": {"part": right[0], "pin": right[1]},
                                    "status": weakest, "how": "rejoined"})


def apply(design: dict, operations: list[dict]) -> dict:
    """A changed copy of `design`. Raises BadOperation without touching the original."""
    out = copy.deepcopy(design)
    if len(operations) > 80:
        raise BadOperation("too many operations")
    for raw in operations:
        op = {k: str(raw.get(k) or "").strip() for k in FIELDS}
        ids = {p["id"] for p in out["parts"]}
        if op["op"] == "add_part":
            if not ID.fullmatch(op["id"]) or op["id"] in ids:
                raise BadOperation(f"new part needs an unused id, not '{op['id']}'")
            if op["type"] not in D.LIBRARY:
                raise BadOperation(f"unknown part type {op['type']}")
            out["parts"].append({"id": op["id"], "type": op["type"], "name": op["name"][:80] or op["type"],
                                 "value": op["value"][:24], "certainty": "high"})
        elif op["op"] in ("remove_part", "update_part"):
            part = next((p for p in out["parts"] if p["id"] == op["id"]), None)
            if part is None:
                raise BadOperation(f"there is no part {op['id']}")
            if op["op"] == "update_part":
                part.update({k: op[k][:80] for k in ("name", "value") if op[k]})
                continue
            for terminal in [t for g in D.nets(out) for t in g if t[0] == op["id"]]:
                if any(terminal in g for g in D.nets(out)):
                    _detach(out, terminal)
            out["parts"].remove(part)
            out["wires"] = [w for w in out["wires"] if op["id"] not in (w["a"]["part"], w["b"]["part"])]
        elif op["op"] == "connect":
            a, b = _end(out, op["a_part"], op["a_pin"]), _end(out, op["b_part"], op["b_pin"])
            if a == b:
                raise BadOperation("cannot connect a pin to itself")
            out["wires"] = [w for w in out["wires"] if not (w.get("status") == "rejected" and {D.key(w["a"]), D.key(w["b"])} == {D.key(a), D.key(b)})]
            if not any({D.key(a), D.key(b)} <= set(g) for g in D.nets(out)):
                out["wires"].append({"a": a, "b": b, "status": "proposed", "how": "proposed"})
        elif op["op"] == "detach":
            end = _end(out, op["a_part"], op["a_pin"])
            _detach(out, D.key(end))
        else:
            raise BadOperation(f"unknown operation {op['op']}")
    return out


def describe(op: dict) -> str:
    pin = lambda s: f"{op.get(s + '_part')}.{op.get(s + '_pin')}"
    kind = op.get("op")
    if kind == "add_part":
        return f"Add {op.get('id')} ({op.get('name') or op.get('type')}{' ' + op['value'] if op.get('value') else ''})"
    if kind == "remove_part":
        return f"Remove {op.get('id')}"
    if kind == "update_part":
        return f"Change {op.get('id')} to {op.get('value') or op.get('name')}"
    if kind == "connect":
        return f"Connect {pin('a')} to {pin('b')}"
    return f"Disconnect {pin('a')}"


def evaluate(design: dict, operations: list[dict]) -> dict:
    """What the change does, according to the deterministic checks."""
    try:
        after = apply(design, operations)
    except BadOperation as exc:
        return {"applicable": False, "reason": str(exc), "steps": [describe(o) for o in operations]}
    before = [f["message"] for f in full_check(design)]
    now = full_check(after)
    return {"applicable": True, "steps": [describe(o) for o in operations],
            "fixes": [m for m in before if m not in [f["message"] for f in now]],
            "introduces": [f for f in now if f["message"] not in before],
            "parts_delta": len(after["parts"]) - len(design["parts"])}


def changed_terminals(before: dict, after: dict) -> set:
    nets = lambda d: {t: frozenset(g) for g in D.nets(d) for t in g}
    old, new = nets(before), nets(after)
    return {t for t in new if old.get(t) != new[t]}
