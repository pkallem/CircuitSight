"""SPICE and KiCad netlist export."""
from __future__ import annotations

from .board import strip_of
from .circuit import Circuit
from .graph import net_map

DEFAULT_R, DEFAULT_C = 1000.0, 1e-6
_LED_MODELS = {  # illustrative generic models, not fitted to a datasheet part
    "red": "D(IS=1e-18 N=1.9 RS=5)", "yellow": "D(IS=1e-19 N=2.0 RS=5)",
    "green": "D(IS=1e-20 N=2.0 RS=5)", "blue": "D(IS=1e-22 N=2.4 RS=8)",
    "white": "D(IS=1e-22 N=2.4 RS=8)",
}


def _spice_id(prefix: str, cid: str) -> str:
    return f"{prefix}_{''.join(ch if ch.isalnum() else '_' for ch in cid)}"


def to_spice(circuit: Circuit, analysis: str = ".op", source: str | None = None) -> tuple[str, list[str]]:
    """Return (netlist text, warnings). Assumed values are reported, never silent."""
    nets = net_map(circuit)
    lines, models, warnings = [f"* CircuitSight: {circuit.name}"], {}, []
    for c in circuit.components:
        a, b = (nets[strip_of(h)] for h in c.pins)
        if c.kind == "resistor":
            if c.value is None:
                warnings.append(f"{c.id}: resistance unknown, assumed {DEFAULT_R:g} ohm")
            lines.append(f"{_spice_id('R', c.id)} {a} {b} {c.value or DEFAULT_R:g}")
        elif c.kind == "capacitor":
            if c.value is None:
                warnings.append(f"{c.id}: capacitance unknown, assumed {DEFAULT_C:g} F")
            lines.append(f"{_spice_id('C', c.id)} {a} {b} {c.value or DEFAULT_C:g}")
        elif c.kind in ("led", "diode"):
            color = c.attrs.get("color", "red")
            model = f"LED_{color}" if c.kind == "led" else "DGEN"
            models[model] = _LED_MODELS.get(color, _LED_MODELS["red"]) if c.kind == "led" else "D(IS=2.5e-9 N=1.75 RS=0.6)"
            lines.append(f"{_spice_id('D', c.id)} {a} {b} {model}")
        elif c.kind == "switch" and not c.attrs.get("closed"):
            lines.append(f"* {c.id}: open switch")
    if circuit.supply:
        plus, minus = (nets[strip_of(h)] for h in (circuit.supply.plus, circuit.supply.minus))
        lines.append(f"V_SUPPLY {plus} {minus} {source or f'DC {circuit.supply.volts:g}'}")
    else:
        warnings.append("no supply declared: nothing drives the circuit")
    lines += [f".model {name} {body}" for name, body in sorted(models.items())]
    lines += ["* leak to ground so floating nets do not make the matrix singular",
              ".options rshunt=1e12", analysis, ".end"]
    return "\n".join(lines) + "\n", warnings


def to_kicad_netlist(circuit: Circuit) -> str:
    """KiCad S-expression netlist (for pcbnew import). Wires become net merges."""
    nets = net_map(circuit)
    library = {"resistor": ("Device", "R", "R"), "capacitor": ("Device", "C", "C"),
               "led": ("Device", "LED", "D"), "diode": ("Device", "D", "D"),
               "switch": ("Switch", "SW_SPST", "SW")}
    comps, members, counts = [], {}, {}
    for c in circuit.components:
        if c.kind == "wire":
            continue
        lib, part, prefix = library[c.kind]
        counts[prefix] = counts.get(prefix, 0) + 1
        ref = f"{prefix}{counts[prefix]}"
        value = f"{c.value:g}" if c.value is not None else part
        comps.append(f'    (comp (ref "{ref}") (value "{value}") (libsource (lib "{lib}") (part "{part}")))')
        # KiCad's LED/D symbols number the cathode 1 and the anode 2.
        numbers = ("2", "1") if c.kind in ("led", "diode") else ("1", "2")
        for number, hole in zip(numbers, c.pins):
            members.setdefault(nets[strip_of(hole)], []).append((ref, number))
    if circuit.supply:
        comps.append(f'    (comp (ref "J1") (value "Supply {circuit.supply.volts:g}V") (libsource (lib "Connector") (part "Conn_01x02")))')
        for number, hole in (("1", circuit.supply.plus), ("2", circuit.supply.minus)):
            members.setdefault(nets[strip_of(hole)], []).append(("J1", number))
    blocks = []
    for code, (name, nodes) in enumerate(sorted(members.items()), 1):
        inner = " ".join(f'(node (ref "{r}") (pin "{p}"))' for r, p in nodes)
        blocks.append(f'    (net (code "{code}") (name "{"GND" if name == "0" else name}") {inner})')
    return ('(export (version "E")\n  (components\n' + "\n".join(comps) + ")\n  (nets\n"
            + "\n".join(blocks) + "))\n")
