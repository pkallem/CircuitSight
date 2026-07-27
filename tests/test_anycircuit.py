from fastapi.testclient import TestClient

from circuitsight.anycircuit import design, diagram, reader


def part(pid, kind):
    return {"id": pid, "type": kind, "name": pid}


def wire(a, b, how="traced"):
    return {"a": dict(zip(("part", "pin"), a.split("."))), "b": dict(zip(("part", "pin"), b.split("."))), "how": how}


def sensor(trig="D2", echo="D3", sid="US1"):
    return {"summary": "s", "could_not_see": [], "photo_advice": [],
            "parts": [part("U1", "arduino_uno"), part(sid, "hc_sr04_ultrasonic")],
            "wires": [wire("U1.5V", f"{sid}.VCC"), wire("U1.GND", f"{sid}.GND"),
                      wire(f"U1.{trig}", f"{sid}.TRIG"), wire(f"U1.{echo}", f"{sid}.ECHO")]}


def test_identical_reads_agree_despite_different_ids_and_pin_spelling():
    merged = design.merge(sensor(), sensor(trig="2", sid="S9"))
    assert [w["status"] for w in merged["wires"]] == ["agreed"] * 4


def test_conflicting_reads_are_kept_out_of_the_netlist():
    merged = design.merge(sensor(), sensor(trig="D3", echo="D2"))
    assert [w["status"] for w in merged["wires"]] == ["agreed"] * 2 + ["disputed"] * 4
    assert not any({("U1", "D2"), ("U1", "D3")} <= set(net) for net in design.nets(merged))
    assert design.questions(merged)[0]["status"] == "disputed"


def test_guesses_stay_guesses_and_models_never_confirm():
    reading = sensor()
    reading["wires"][0]["how"] = "guessed"
    statuses = {w["status"] for w in design.merge(reading, reading)["wires"]}
    assert statuses == {"agreed", "guessed"}


def test_checks_find_shorts_missing_power_and_bad_pins():
    bad = {"parts": [part("U1", "arduino_uno"), part("D1", "led"), part("S", "servo")],
           "wires": [wire("U1.5V", "U1.GND"), wire("D1.A", "U1.D13"), wire("D1.K", "U1.GND"), wire("S.SIG", "U1.D99")]}
    messages = " ".join(f["message"] for f in design.check(design.merge(bad, None)))
    for expected in ("supply short", "No series resistor", "S.VCC is not connected", "no pin D99"):
        assert expected in messages


def test_rejecting_a_wire_removes_it_and_diagram_escapes_text():
    merged = design.merge(sensor(), None)
    design.apply_check(merged, 2, False)
    assert not any(("U1", "D2") in net for net in design.nets(merged))
    merged["parts"][0]["name"] = "<script>"
    assert "<script>" not in diagram.svg(merged)


def test_scoring_against_an_answer_key():
    from circuitsight.anycircuit.score import score
    truth = sensor()
    assert score(truth, design.merge(sensor(sid="X"), sensor(sid="Y")))["drawn_correct"] == 4
    wrong = score(truth, design.merge(sensor(trig="D7"), None))
    assert (wrong["drawn"], wrong["drawn_correct"]) == (4, 3)
