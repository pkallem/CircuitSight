"""Numbers and electrical sense for a bench design, without any model.

ngspice computes the passive circuit around each controller pin with that pin driven HIGH.
Modules (sensors, displays, chips) are not modelled.
"""
from __future__ import annotations

import re

from ..anycircuit import boards as B
from ..anycircuit import design as D
from ..export import _LED_MODELS
from .dc import SolveError, solve

PIN_OHMS = 25.0                 # typical output resistance of a controller pin
LED_LIMIT = 20.0                # mA, a small indicator LED
OUTPUTS = ("ECHO", "OUT", "DO", "AO", "AOUT", "S", "TXD", "TX", "INT", "DT", "SQW", "VRX", "VRY", "MISO", "SDA", "SCL")
QUIET_3V3 = ("pir_hcsr501",)    # powered from 5 V but drives its output at 3.3 V
PASSIVE = ("resistor", "photoresistor", "potentiometer", "led", "diode")


def ohms(text) -> float | None:
    """'220 ohm', '4k7', '2,2k', 'R47', '1Meg', '330Ω ±5%' -> ohms. None if it is not a resistance."""
    s = str(text or "").strip().replace("Ω", " ohm ").split("(")[0]
    s = re.sub(r"(?:±|\+/-)\s*[\d.]+\s*%|\b[\d.]+\s*%", " ", s)
    s = re.sub(r"^(\d+),(\d{1,2})(?=\s*[kKmM])", r"\1.\2", s.strip()).replace(",", "")
    s = re.sub(r"(?i)kilo", "k", re.sub(r"(?i)meg(?:a)?", "M", s))
    s = re.sub(r"(?i)ohms?\b", " ", s)
    s = re.sub(r"(\d)\s+([kKmMrR])\b", r"\1\2", s).strip()
    token = s.split()[0] if s else ""
    if m := re.fullmatch(r"[rR](\d+)", token):
        return float(f"0.{m[1]}")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kKmMrR])?(\d+)?", token)
    if not m:
        return None
    number, unit, tail = m.groups()
    if tail and (not unit or "." in number):
        return None
    value = float(f"{number}.{tail}") if tail else float(number)
    return value * {"k": 1e3, "m": 1e6, "r": 1.0, "": 1.0}[(unit or "").lower()]


def _colour(part: dict) -> str:
    for text in (part.get("value"), part.get("name")):
        words = re.findall(r"[a-z]+", str(text or "").lower())
        if found := next((c for c in _LED_MODELS if c in words), None):
            return found
    return "red"


def _nodes(design: dict) -> dict:
    node = {}
    for i, group in enumerate(D.nets(design), 1):
        ground = any(pin in ("GND",) or (pin == "-" and _type(design, p) == "battery") for p, pin in group)
        for terminal in group:
            node[terminal] = "0" if ground else f"n{i}"
    return node


def _type(design: dict, pid: str) -> str:
    return next((p["type"] for p in design["parts"] if p["id"] == pid), "other")


def _simulate(design: dict, node: dict, drive: tuple | None, controllers: list[str],
              swapped: str | None = None) -> tuple[dict, float]:
    """Signed currents (mA) through every passive part, and out of the driven pin.

    drive is (controller, pin, volts). Buttons are taken as pressed. swapped turns one LED round.
    """
    n = lambda pid, pin: node.get((pid, pin), f"o_{re.sub(r'[^A-Za-z0-9]', '_', pid + pin)}")
    sources, resistors, diodes = [], [], []
    for c in controllers:
        for pin, volts in B.RAILS.items():
            if (c, pin) in node and node[c, pin] != "0" and not any(s[0] == node[c, pin] for s in sources):
                sources.append((node[c, pin], "0", volts))
    if drive:
        driven = len(sources)
        sources.append(("drv", "0", drive[2]))
        resistors.append((None, "drv", node[drive[0], drive[1]], PIN_OHMS))
    for i, p in enumerate(design["parts"]):
        pid, kind = p["id"], p["type"]
        if kind == "battery" and (pid, "+") in node:
            found = re.search(r"(\d+(?:\.\d+)?)\s*[vV]", f"{p.get('value', '')} {p.get('name', '')}")
            if node[pid, "+"] != "0" and not any(s[0] == node[pid, "+"] for s in sources):
                sources.append((node[pid, "+"], n(pid, "-"), float(found[1]) if found else 9.0))
        elif kind == "pushbutton":
            resistors.append((None, n(pid, "1"), n(pid, "2"), 0.05))
        elif kind in ("resistor", "photoresistor"):
            value = ohms(p.get("value"))
            if value is None and kind == "photoresistor":
                value = 10e3
            if value is not None:
                resistors.append((pid, n(pid, "1"), n(pid, "2"), max(value, 0.001)))
        elif kind == "potentiometer":
            half = (ohms(p.get("value")) or 10e3) / 2
            resistors += [(None, n(pid, "1"), n(pid, "W"), half), (None, n(pid, "W"), n(pid, "2"), half)]
        elif kind in ("led", "diode"):
            model = _LED_MODELS[_colour(p)] if kind == "led" else "D(IS=2.5e-9 N=1.75 RS=0.6)"
            anode, cathode = (n(pid, "K"), n(pid, "A")) if swapped == pid else (n(pid, "A"), n(pid, "K"))
            diodes.append((pid, anode, cathode, model))
    if not any(r[0] for r in resistors) and not diodes:
        return {}, 0.0
    amps, supplied = solve(sources, resistors, diodes)
    return {key: value * 1000 for key, value in amps.items()}, supplied[driven] * 1000 if drive else 0.0


def _reaches_led(design: dict, node: dict, start: str) -> bool:
    """Is there an LED within the passive parts hanging off this net?"""
    seen, frontier = set(), [start]
    while frontier:
        net = frontier.pop()
        for p in design["parts"]:
            if p["type"] not in PASSIVE:
                continue
            ends = {node.get((p["id"], pin)) for pin in D.LIBRARY[p["type"]]["pins"]}
            if net in ends and p["id"] not in seen:
                seen.add(p["id"])
                if p["type"] == "led":
                    return True
                frontier += [e for e in ends if e and e not in ("0", net)]
    return False


def rules(design: dict) -> list[dict]:
    """Wiring mistakes that need no simulation."""
    node, out = _nodes(design), []

    def add(severity, message, pid):
        out.append({"severity": severity, "message": message, "parts": [pid]})

    types = {p["id"]: p["type"] for p in design["parts"]}
    controllers = {p["id"]: B.BOARDS[p["type"]] for p in design["parts"] if B.is_board(p["type"])}
    on = lambda net: [(pid, pin) for (pid, pin), x in node.items() if x == net]
    signals_on = lambda net: [(pid, pin) for pid, pin in on(net) if pid in controllers and pin in controllers[pid]["signals"]]
    rail_on = lambda net: max((B.RAILS[pin] for pid, pin in on(net) if pid in controllers and pin in B.RAILS), default=None)

    for pid, board in controllers.items():
        for (other, pin), net in node.items():
            if other != pid:
                continue
            driven = any(q in ("ECHO", "OUT", "DO") or types[p] == "led" for p, q in on(net) if p != pid)
            if pin in board["input_only"] and any(types[p] == "led" for p, _ in on(net)):
                add("error", f"{pin} on the {board['name']} is input only, so it cannot drive that LED", pid)
            if pin in board["caution"] and driven and pin != board["led"]:
                add("warning", f"{pin} on the {board['name']}: {board['caution'][pin]}", pid)
            if not board["tolerant5"] and pin in board["signals"] and rail_on(net) == 5.0:
                add("error", f"5 V is wired straight to {pin}; the {board['name']} is a 3.3 V board", pid)

    for p in design["parts"]:
        pid, kind, info = p["id"], p["type"], D.LIBRARY[p["type"]]
        if B.is_board(kind):
            continue
        pins = {pin for (other, pin) in node if other == pid}
        supply = next((v for pin in info.get("power", ()) if pin != "GND" and (pid, pin) in node
                       and (v := rail_on(node[pid, pin])) is not None), None)
        if kind == "led":
            a, k = node.get((pid, "A")), node.get((pid, "K"))
            if a == "0" and k or k and rail_on(k) is not None:
                add("error", f"{pid} looks backwards: the anode should face the supply or pin, the cathode ground", pid)
        if supply and info.get("volts"):
            low, high = info["volts"]
            if high is not None and supply > high + 0.05:
                add("error", f"{pid} ({info['name']}) takes at most {high} V but is powered from {supply} V", pid)
            if low is not None and supply < low - 0.05:
                add("warning", f"{pid} ({info['name']}) needs at least {low} V but is powered from {supply} V", pid)
        for signal in pins & set(OUTPUTS):
            for board_id, board_pin in signals_on(node[pid, signal]):
                board = controllers[board_id]
                if supply == 5.0 and not board["tolerant5"] and kind not in QUIET_3V3:
                    add("error" if signal == "ECHO" else "warning",
                        f"{pid}.{signal} can output 5 V, but {board_pin} on the {board['name']} takes 3.3 V: use a divider or level shifter"
                        if signal == "ECHO" else
                        f"{pid} is powered from 5 V, so {signal} may put 5 V on {board_pin} of a 3.3 V board", pid)
        if "AO" in pins or "AOUT" in pins:
            signal = "AO" if "AO" in pins else "AOUT"
            for board_id, board_pin in signals_on(node[pid, signal]):
                if board_pin not in controllers[board_id]["analog"] and kind != "pcf8591":
                    add("warning", f"{pid}.{signal} goes to {board_pin}, which cannot read an analog value", pid)
        if {"SDA", "SCL"} <= set(info["pins"]) and "MOSI" not in info["pins"]:
            for signal, key in (("SDA", "sda"), ("SCL", "scl")):
                for board_id, board_pin in signals_on(node.get((pid, signal), "-")):
                    expected = controllers[board_id]["i2c"].get(key)
                    if expected and board_pin not in (expected, signal):
                        add("warning", f"{pid}.{signal} should go to {expected} for hardware I2C on the {controllers[board_id]['name']}", pid)
        if kind == "servo" and node.get((pid, "VCC")) and rail_on(node[pid, "VCC"]) == 5.0:
            add("warning", f"{pid} draws current spikes; powering it from the board's 5V can reset the controller", pid)
    return out


def report(design: dict) -> dict:
    """{'rows': computed currents, 'findings': problems, 'note': what was not modelled}"""
    node, findings, rows = _nodes(design), rules(design), []
    controllers = [p["id"] for p in design["parts"] if B.is_board(p["type"])]
    parts = {p["id"]: p for p in design["parts"]}
    for p in parts.values():
        if p["type"] == "resistor" and (p["id"], "1") in node and not ohms(p.get("value")):
            findings.append({"severity": "warning", "parts": [p["id"]],
                             "message": f"{p['id']} has no readable value, so currents through it are unknown"})
    pins = sorted((pid, pin) for (pid, pin), net in node.items()
                  if pid in controllers and net != "0"
                  and pin in B.BOARDS[parts[pid]["type"]]["signals"] and _reaches_led(design, node, net))
    logic = {p["id"]: B.BOARDS[p["type"]] for p in design["parts"] if B.is_board(p["type"])}
    drives = [None] + [(pid, pin, volts) for pid, pin in pins for volts in (logic[pid]["logic"], 0)]
    seen: set = set()
    try:
        lit: set = set()
        for drive in drives:
            currents, pin_ma = _simulate(design, node, drive, controllers)
            name = drive and (f"{drive[0]} {drive[1]}" if len(controllers) > 1 else drive[1])
            label = f"{name} {'HIGH' if drive[2] else 'LOW'}" if drive else "power on"
            for pid, ma in currents.items():
                if parts[pid]["type"] in ("led", "diode"):
                    if ma > 0.05:
                        lit.add(pid)
                if abs(ma) < 0.05 or (pid, round(abs(ma), 1)) in seen:
                    continue
                seen.add((pid, round(abs(ma), 1)))
                r = ohms(parts[pid].get("value"))
                power = (ma / 1000) ** 2 * r * 1000 if parts[pid]["type"] == "resistor" and r else None
                rows.append({"when": label, "part": pid, "mA": round(abs(ma), 2),
                             "mW": None if power is None else round(power, 1)})
                if parts[pid]["type"] == "led" and ma > LED_LIMIT:
                    findings.append({"severity": "error", "parts": [pid],
                                     "message": f"{pid} would carry {ma:.0f} mA when {label}; small LEDs are rated about 20 mA"})
                if power and power > 250:
                    findings.append({"severity": "error", "parts": [pid],
                                     "message": f"{pid} would dissipate {power:.0f} mW, more than a quarter-watt resistor takes"})
            if drive and abs(pin_ma) >= 0.05:
                rows.append({"when": label, "part": f"pin {name}", "mA": round(abs(pin_ma), 2), "mW": None})
                limit, most = logic[drive[0]]["ma"]
                if abs(pin_ma) > limit:
                    verb = "source" if drive[2] else "sink"
                    findings.append({"severity": "error" if abs(pin_ma) > most else "warning", "parts": [],
                                     "message": f"Pin {name} would {verb} {abs(pin_ma):.0f} mA (keep under {limit}, never over {most})"})
        flagged = {f["parts"][0] for f in findings if "backwards" in f["message"]}
        for p in design["parts"]:
            pid = p["id"]
            if p["type"] != "led" or pid in lit | flagged or not {(pid, "A"), (pid, "K")} <= set(node):
                continue
            if any(_simulate(design, node, d, controllers, swapped=pid)[0].get(pid, 0) > 0.05 for d in drives):
                findings.append({"severity": "error", "parts": [pid],
                                 "message": f"{pid} looks backwards: it can never light this way round"})
    except SolveError as exc:
        return {"rows": [], "findings": findings, "note": f"No simulation: {exc}"}
    unique = list({f["message"]: f for f in findings}.values())
    return {"rows": rows, "findings": unique,
            "note": "Generic part models. Pins are at logic level or 0 V behind 25 Ω, one at a time, with buttons pressed. Sensors, displays, transistors and chips are not modelled."}


def full_check(design: dict) -> list[dict]:
    base = D.check(design)
    known = {f["message"] for f in base}
    return base + [f for f in report(design)["findings"] if f["message"] not in known]


def build_steps(design: dict) -> list[dict]:
    """Connections still to make or confirm, power and ground first."""
    names = {p["id"]: p.get("name") or p["type"] for p in design["parts"]}
    steps = []
    for i, w in enumerate(design["wires"]):
        if w["status"] in ("confirmed", "rejected") or (w.get("alternative")):
            continue
        pins = {w["a"]["pin"], w["b"]["pin"]}
        rank = 0 if "GND" in pins else 1 if pins & {"5V", "3V3", "VCC"} else 2
        ends = [f"{names.get(e['part'], e['part'])} ({e['part']}) pin {e['pin']}" for e in (w["a"], w["b"])]
        steps.append((rank, i, {"wire": i, "text": f"Connect {ends[0]} to {ends[1]}."}))
    return [s for _, _, s in sorted(steps, key=lambda x: x[:2])]
