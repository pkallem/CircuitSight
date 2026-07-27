import math

import numpy as np
import pytest

from circuitsight import Circuit, Component, Supply
from circuitsight.board import Board, strip_of
from circuitsight.checks import check
from circuitsight.export import to_kicad_netlist, to_spice
from circuitsight.graph import net_map, same_netlist
from circuitsight.measure import resistance_matrix
from circuitsight.sim import find_ngspice, operating_point, transient, SimulationError


def led_circuit(resistor=330.0, hole="a10") -> Circuit:
    return Circuit([Component("W1", "wire", ("T+4", hole)), Component("R1", "resistor", ("b10", "b15"), resistor),
                    Component("D1", "led", ("c15", "c18")), Component("W2", "wire", ("a18", "T-5"))], Supply())


def test_board_topology():
    assert len(Board().holes) == 830
    assert strip_of("a12") == strip_of("e12") != strip_of("f12")
    assert strip_of("T+3") == strip_of("T+61") != strip_of("B+3")
    for bad in ("k1", "a64", "T+2", "a0"):
        with pytest.raises(ValueError):
            strip_of(bad)


def test_nets_and_netlist_equivalence():
    nets = net_map(led_circuit())
    assert nets["T-"] == "0" and nets["T+"] == nets["top10"]
    # A different hole in the same strip is the same netlist; a new column is not.
    assert same_netlist(led_circuit(hole="a10"), led_circuit(hole="d10"))
    assert not same_netlist(led_circuit(), led_circuit(hole="a11"))
    assert not same_netlist(led_circuit(), led_circuit(resistor=1000.0))


def test_unpolarised_pins_interchange_but_led_does_not():
    base = led_circuit()
    swapped_r = led_circuit()
    swapped_r.get("R1").pins = ("b15", "b10")
    reversed_d = led_circuit()
    reversed_d.get("D1").pins = ("c18", "c15")
    assert same_netlist(base, swapped_r)
    assert not same_netlist(base, reversed_d)


def test_exports():
    text, warnings = to_spice(led_circuit())
    assert "R_R1 N" in text and "D_D1" in text and "V_SUPPLY" in text and not warnings
    assert "assumed" in to_spice(led_circuit(resistor=None))[1][0]
    kicad = to_kicad_netlist(led_circuit())
    assert kicad.count("(") == kicad.count(")") and '(name "GND")' in kicad


def test_equivalent_resistance():
    c = Circuit([Component("R1", "resistor", ("a1", "a5"), 100), Component("R2", "resistor", ("b1", "b5"), 100),
                 Component("R3", "resistor", ("c5", "c9"), 200), Component("C1", "capacitor", ("a9", "a20"), 1e-6)])
    r = resistance_matrix(c, [("strip", "top1"), ("strip", "top9"), ("strip", "top20"), ("lead", "R1", 0)])
    assert r[0, 1] == pytest.approx(250) and math.isinf(r[0, 2]) and r[0, 3] == pytest.approx(0)


def test_static_checks():
    c = led_circuit()
    c.get("W2").pins = ("a40", "T-5")
    assert {i["code"] for i in check(c, simulate=False)} == {"floating_pin"}
    short = Circuit([Component("W1", "wire", ("T+4", "T-4"))], Supply())
    assert check(short)[0]["code"] == "supply_short"


try:
    find_ngspice()
    HAVE_NGSPICE = True
except SimulationError:
    HAVE_NGSPICE = False
needs_ngspice = pytest.mark.skipif(not HAVE_NGSPICE, reason="ngspice not installed")


@needs_ngspice
def test_simulation_matches_ohms_law():
    result = operating_point(led_circuit())
    r, d = result["components"]["R1"], result["components"]["D1"]
    assert r["current"] == pytest.approx(d["current"], rel=1e-3)
    assert r["voltage"] + d["voltage"] == pytest.approx(5.0, rel=1e-3)
    assert {i["code"] for i in check(led_circuit(resistor=10.0))} >= {"led_overcurrent"}


@needs_ngspice
def test_rc_transient():
    c = Circuit([Component("W1", "wire", ("T+4", "a1")), Component("R1", "resistor", ("b1", "b5"), 1000),
                 Component("C1", "capacitor", ("c5", "c9"), 1e-5), Component("W2", "wire", ("a9", "T-5"))], Supply())
    t = transient(c, duration=0.01)  # one time constant
    voltage = t["nodes"][net_map(c)["top5"]][-1]
    assert voltage == pytest.approx(5 * (1 - np.exp(-1)), rel=0.02)
