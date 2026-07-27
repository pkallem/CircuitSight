import pytest

from circuitsight.workspace import agents, analysis, firmware, ops

from test_workbench import BLINK, link, op

blink = lambda: ops.apply(ops.empty(), BLINK)


@pytest.mark.parametrize("text,value", [("220 ohm", 220), ("4k7", 4700), ("10K", 10000), ("1M", 1e6),
                                        ("330Ω", 330), ("4.7 kohm", 4700), ("red", None), ("", None)])
def test_resistor_values(text, value):
    assert analysis.ohms(text) == value


def test_led_current_matches_ohms_law_roughly():
    rows = {r["part"]: r for r in analysis.report(blink())["rows"]}
    assert 6 < rows["D1"]["mA"] < 11 and rows["pin D13"]["mA"] == pytest.approx(rows["D1"]["mA"], abs=0.05)


def test_too_small_a_resistor_and_a_backwards_led_are_errors():
    hot = ops.apply(blink(), [op("update_part", id="R1", value="10")])
    assert any("D1 would carry" in f["message"] for f in analysis.full_check(hot))
    backwards = ops.apply(ops.empty(), BLINK[:3] + [link("U1.13", "R1.1"), link("R1.2", "D1.K"), link("D1.A", "U1.GND")])
    assert any("backwards" in f["message"] for f in analysis.full_check(backwards))


def test_firmware_pins_are_compared_with_the_wiring():
    good = "const int LED = 13; void setup(){pinMode(LED, OUTPUT);} void loop(){digitalWrite(LED, HIGH);} // pin 7"
    assert firmware.check(blink(), good) == []
    bad = "#define LED 9\nvoid setup(){pinMode(LED, OUTPUT); analogWrite(7, 3); analogRead(8);}"
    found = " ".join(firmware.check(blink(), bad))
    for expected in ("uses D9", "no PWM", "not an analog pin"):
        assert expected in found


def test_a_faulty_proposal_is_sent_back_once(monkeypatch):
    def proposal(ops_list):
        return {"headline": "h", "questions": [], "proposals": [
            {"title": "t", "why": "", "gain": "", "cost": "", "priority": "must", "operations": ops_list}]}
    answers = [proposal([link("U1.5V", "U1.GND")]), proposal([])]
    prompts = []
    monkeypatch.setattr(agents.reader, "ask", lambda prompt, schema: prompts.append(prompt) or answers.pop(0))
    result = agents.run("review", {"objective": "x"}, blink())
    assert len(prompts) == 2 and "supply short" in prompts[1] and result["corrected"]


def circuit(*wires, extra=()):
    base = [op("add_part", id="U1", type="arduino_uno"), op("add_part", id="R1", type="resistor", value="220 ohm"),
            op("add_part", id="D1", type="led", value="red")]
    return ops.apply(ops.empty(), base + list(extra) + [link(*w.split()) for w in wires])


def messages(design):
    return " | ".join(f["message"] for f in analysis.full_check(design))


def test_reversed_and_active_low_leds_are_caught():
    assert "backwards" in messages(circuit("U1.D13 D1.K", "D1.A R1.1", "R1.2 U1.GND"))
    low = ops.apply(circuit("U1.5V R1.1", "R1.2 D1.A", "D1.K U1.D9"), [op("update_part", id="R1", value="10")])
    assert "would sink" in messages(low)
    assert "backwards" not in messages(circuit("U1.5V R1.1", "R1.2 D1.A", "D1.K U1.D9"))


def test_a_button_that_shorts_the_supply():
    button = [op("add_part", id="S1", type="pushbutton")]
    assert "supply short" in messages(circuit("U1.5V S1.1", "S1.2 U1.GND", extra=button))


def test_two_boards_still_simulate():
    two = circuit("U1.D13 R1.1", "R1.2 D1.A", "D1.K U1.GND", "U2.D13 R2.1", "R2.2 D2.A", "D2.K U2.GND", "U1.GND U2.GND",
                  extra=[op("add_part", id="U2", type="arduino_nano"), op("add_part", id="R2", type="resistor", value="10"),
                         op("add_part", id="D2", type="led")])
    assert analysis.report(two)["rows"] and "D2 would carry" in messages(two)


@pytest.mark.parametrize("text,value", [("2,2k", 2200), ("10 kiloohm", 10000), ("0 ohm", 0), ("1Meg", 1e6),
                                        ("R47", 0.47), ("220ohm±5%", 220), ("1,000 ohm", 1000)])
def test_more_resistor_spellings(text, value):
    assert analysis.ohms(text) == value


@pytest.mark.parametrize("code,pins", [
    ("const int red = 9, green = 10; void f(){digitalWrite(red,1); digitalWrite(green,1);}", {"D9", "D10"}),
    ("analogRead(0);", {"A0"}), ("attachInterrupt(digitalPinToInterrupt(2), f, RISING);", {"D2"}),
    ("shiftOut(11, 12, MSBFIRST, x);", {"D11", "D12"}), ("#define LED (9)\ndigitalWrite(LED,1);", {"D9"}),
    ("if(c=='\"') x(); digitalWrite(9,1); Serial.print(\"a\");", {"D9"}),
])
def test_firmware_spellings(code, pins):
    assert set(firmware.used_pins(code)[0]) == pins


def test_unknown_pin_expressions_do_not_claim_a_wire_is_unused():
    assert firmware.check(blink(), "int p[]={13}; void f(){pinMode(p[0],OUTPUT);}") == []


@pytest.mark.parametrize("colour,ohm,volts", [("red", 220, 5), ("white", 100, 5), ("blue", 1000, 3.3), ("green", 10, 5)])
def test_the_built_in_solver_agrees_with_ngspice(colour, ohm, volts):
    import shutil

    from circuitsight.export import _LED_MODELS
    from circuitsight.sim import _run
    from circuitsight.workspace.dc import solve
    if not shutil.which("ngspice") and not __import__("os").path.exists("/opt/homebrew/bin/ngspice"):
        pytest.skip("ngspice not installed")
    netlist = (f"t\nVs in 0 {volts}\nR1 in m {ohm}\nVm m a 0\nD1 a 0 M\n.model M {_LED_MODELS[colour]}\n.op\n.end\n")
    reference = _run(netlist, ["i(vm)"])[0][1]
    mine, _ = solve([("in", "0", volts)], [("R1", "in", "a", ohm)], [("D1", "a", "0", _LED_MODELS[colour])])
    assert mine["D1"] == pytest.approx(reference, rel=0.02)
