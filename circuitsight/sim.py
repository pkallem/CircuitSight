"""ngspice batch simulation."""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from .circuit import Circuit
from .export import to_spice
from .graph import net_map


class SimulationError(RuntimeError):
    pass


def find_ngspice() -> str:
    for candidate in (shutil.which("ngspice"), "/opt/homebrew/bin/ngspice", "/usr/local/bin/ngspice"):
        if candidate and Path(candidate).exists():
            return candidate
    raise SimulationError("ngspice not found. macOS: brew install ngspice")


def _run(netlist: str, vectors: list[str]) -> list[list[float]]:
    """Run a netlist and return rows of (scale, value) pairs written by wrdata."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder, "out.data")
        analysis = next(l for l in netlist.splitlines() if l == ".op" or l.startswith(".tran "))[1:]
        control = f".control\nset filetype=ascii\n{analysis}\nwrdata {out} {' '.join(vectors)}\nquit\n.endc\n.end\n"
        body = netlist.replace(f".{analysis}\n", "").replace(".end\n", control)
        deck = Path(folder, "deck.cir")
        deck.write_text(body)
        try:
            done = subprocess.run([find_ngspice(), "-b", str(deck)], capture_output=True,
                                  text=True, timeout=30, cwd=folder)
        except subprocess.TimeoutExpired as exc:
            raise SimulationError("ngspice timed out") from exc
        if not out.exists():
            raise SimulationError(f"ngspice failed: {(done.stderr or done.stdout)[-600:]}")
        return [[float(x) for x in line.split()] for line in out.read_text().splitlines() if line.strip()]


def operating_point(circuit: Circuit) -> dict:
    """DC node voltages and per-component voltage, current and power."""
    netlist, warnings = to_spice(circuit, ".op")
    nets = net_map(circuit)
    names = sorted(set(nets.values()) - {"0"})
    voltages = {"0": 0.0}
    if names:
        row = _run(netlist, [f"v({n.lower()})" for n in names])[0]
        voltages.update(dict(zip(names, row[1::2])))
    parts = {}
    from .board import strip_of
    for c in circuit.components:
        if c.kind in ("wire", "switch"):
            continue
        a, b = (voltages[nets[strip_of(h)]] for h in c.pins)
        drop, current = a - b, None
        if c.kind == "resistor":
            current = drop / (c.value or 1000.0)
        elif c.kind == "capacitor":
            current = 0.0
        parts[c.id] = {"voltage": drop, "current": current}
    _diode_currents(circuit, netlist, parts)
    for item in parts.values():
        item["power"] = None if item["current"] is None else abs(item["voltage"] * item["current"])
    return {"node_voltages": voltages, "components": parts, "warnings": warnings}


def _diode_currents(circuit: Circuit, netlist: str, parts: dict) -> None:
    diodes = [c for c in circuit.components if c.kind in ("led", "diode")]
    if not diodes:
        return
    from .export import _spice_id
    vectors = [f"@{_spice_id('D', c.id).lower()}[id]" for c in diodes]
    saved = netlist.replace(".op\n", ".save all " + " ".join(vectors) + "\n.op\n")
    row = _run(saved, vectors)[0]
    for c, current in zip(diodes, row[1::2]):
        parts[c.id]["current"] = current


def transient(circuit: Circuit, duration: float = 0.05, points: int = 400) -> dict:
    """Response to the supply switching on at t = 0, with capacitors discharged."""
    if not circuit.supply:
        raise SimulationError("transient analysis needs a supply")
    if not (math.isfinite(duration) and 0 < duration <= 100 and 10 <= points <= 5000):
        raise SimulationError("duration must be in (0, 100] s and points in [10, 5000]")
    step = duration / points
    source = f"PULSE(0 {circuit.supply.volts:g} 0 {step / 10:g} {step / 10:g} {duration * 2:g})"
    netlist, warnings = to_spice(circuit, f".tran {step:g} {duration:g} uic", source)
    names = sorted(set(net_map(circuit).values()) - {"0"})
    rows = _run(netlist, [f"v({n.lower()})" for n in names])
    return {"time": [r[0] for r in rows],
            "nodes": {n: [r[2 * i + 1] for r in rows] for i, n in enumerate(names)},
            "warnings": warnings}
