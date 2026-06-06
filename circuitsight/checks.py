"""Static and simulation-based design checks."""
from __future__ import annotations

from collections import Counter

from .board import strip_of
from .circuit import Circuit
from .graph import net_map
from .sim import SimulationError, operating_point

LED_MAX_A = 0.020
RESISTOR_MAX_W = 0.25  # assumed 1/4 W unless attrs["rating_w"] says otherwise


def check(circuit: Circuit, simulate: bool = True) -> list[dict]:
    nets = net_map(circuit)
    issues: list[dict] = []

    def add(severity: str, code: str, message: str, component: str | None = None) -> None:
        issues.append({"severity": severity, "code": code, "message": message, "component": component})

    used: Counter = Counter()
    holes: Counter = Counter()
    for c in circuit.components:
        holes.update(c.pins)
        if c.kind != "wire":
            used.update(nets[strip_of(h)] for h in c.pins)
            if nets[strip_of(c.pins[0])] == nets[strip_of(c.pins[1])]:
                add("warning", "shorted_part", f"{c.id}: both leads are on the same net", c.id)
    for hole, n in holes.items():
        if n > 1:
            add("error", "hole_conflict", f"{n} leads in hole {hole}")
    if circuit.supply:
        plus, minus = (nets[strip_of(h)] for h in (circuit.supply.plus, circuit.supply.minus))
        used.update([plus, minus])
        if plus == minus:
            add("error", "supply_short", "supply + and - are directly connected")
            return issues
    for c in circuit.components:
        if c.kind == "wire":
            continue
        for hole in c.pins:
            if used[nets[strip_of(hole)]] < 2:
                add("warning", "floating_pin", f"{c.id}: lead at {hole} connects to nothing", c.id)
    if not (simulate and circuit.supply):
        return issues
    try:
        result = operating_point(circuit)
    except SimulationError as exc:
        add("info", "not_simulated", str(exc))
        return issues
    for c in circuit.components:
        r = result["components"].get(c.id)
        if not r:
            continue
        if c.kind == "led":
            if r["current"] is not None and r["current"] > LED_MAX_A:
                add("error", "led_overcurrent", f"{c.id}: {r['current'] * 1000:.1f} mA exceeds {LED_MAX_A * 1000:.0f} mA", c.id)
            if r["voltage"] < -0.5:
                add("warning", "reverse_polarity", f"{c.id}: reverse biased ({r['voltage']:.2f} V)", c.id)
            if r["voltage"] < -5.0:
                add("error", "led_reverse_voltage", f"{c.id}: reverse voltage above a typical 5 V rating", c.id)
        if c.kind == "resistor" and c.value is not None and r["power"] > c.attrs.get("rating_w", RESISTOR_MAX_W):
            add("error", "resistor_power", f"{c.id}: {r['power']:.2f} W exceeds rating", c.id)
        if c.kind == "capacitor":
            if c.attrs.get("polarized") and r["voltage"] < -0.3:
                add("error", "reverse_polarity", f"{c.id}: polarized capacitor reversed", c.id)
            rating = c.attrs.get("rating_v")
            if rating and abs(r["voltage"]) > rating:
                add("error", "capacitor_voltage", f"{c.id}: above {rating} V rating", c.id)
    return issues
