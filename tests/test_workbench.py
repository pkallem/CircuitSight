import cv2
import numpy as np
import pytest

from circuitsight.anycircuit import design, reader
from circuitsight.server import workbench
from circuitsight.server.app import app
from circuitsight.workspace import agents, export, ops

H = {"X-CircuitSight": "1"}


def op(kind, **kw):
    return {**dict.fromkeys(ops.FIELDS, ""), "op": kind, **kw}


def link(a, b):
    return op("connect", **dict(zip(("a_part", "a_pin", "b_part", "b_pin"), a.split(".") + b.split("."))))


BLINK = [op("add_part", id="U1", type="arduino_uno"), op("add_part", id="D1", type="led"),
         op("add_part", id="R1", type="resistor", value="330"),
         link("U1.13", "R1.1"), link("R1.2", "D1.A"), link("D1.K", "U1.GND")]


def netted(d):
    return [sorted(f"{p}.{pin}" for p, pin in n) for n in design.nets(d)]


def test_operations_build_a_design_without_touching_the_original():
    start = ops.empty()
    built = ops.apply(start, BLINK)
    assert not start["parts"] and len(built["parts"]) == 3
    assert {w["status"] for w in built["wires"]} == {"proposed"}
    assert not design.check(built)


def test_detach_keeps_the_rest_of_the_net_and_remove_cleans_up():
    d = ops.apply(ops.empty(), BLINK + [op("add_part", id="D2", type="led"), link("D2.K", "U1.GND")])
    moved = ops.apply(d, [op("detach", a_part="U1", a_pin="GND")])
    assert ["D1.K", "D2.K"] in netted(moved)
    gone = ops.apply(d, [op("remove_part", id="R1")])
    assert all("R1" not in t for net in netted(gone) for t in net)


@pytest.mark.parametrize("bad", [[link("U1.D99", "D1.A")], [op("add_part", id="D1", type="led")],
                                 [op("add_part", id="<x>", type="led")], [op("explode")],
                                 [op("detach", a_part="D1", a_pin="A"), op("detach", a_part="D1", a_pin="A")]])
def test_bad_operations_are_refused(bad):
    d = ops.apply(ops.empty(), BLINK)
    verdict = ops.evaluate(d, bad)
    assert not verdict["applicable"] and verdict["reason"]


def test_verdict_reports_what_a_change_would_break():
    d = ops.apply(ops.empty(), BLINK)
    verdict = ops.evaluate(d, [link("U1.5V", "U1.GND")])
    assert any("supply short" in f["message"] for f in verdict["introduces"])


def test_bill_of_materials_and_kicad():
    d = ops.apply(ops.empty(), BLINK)
    assert {"part": "Resistor", "value": "330", "qty": 1, "refs": ["R1"]} in export.bom(d)
    assert '(node (ref "R1") (pin "1"))' in export.kicad(d)


def test_workbench_flow(signed_in, monkeypatch):
    proposal = {"title": "Blink", "why": "w", "gain": "g", "cost": "c", "priority": "must", "operations": BLINK}
    monkeypatch.setattr(agents.reader, "ask", lambda *a, **k: {"headline": "h", "proposals": [proposal], "questions": []})
    client = signed_in(app)
    assert client.post("/api/bench", json={"name": "x"}).status_code == 403
    made = client.post("/api/bench", json={"name": "Lamp"}, headers=H).json()
    base = f"/api/bench/{made['project']['id']}"
    assert client.post(f"{base}/agents/draft", json={}, headers=H).status_code == 422  # no objective yet
    client.patch(base, json={"objective": "blink"}, headers=H)
    advised = client.post(f"{base}/agents/draft", json={}, headers=H).json()
    advice = advised["advice"][0]
    assert advice["result"]["proposals"][0]["verdict"]["applicable"]
    assert client.get(f"{base}/diagram.svg", params={"advice": advice["id"], "proposal": 0}).status_code == 200
    applied = client.post(f"{base}/apply", json={"advice": advice["id"], "proposal": 0}, headers=H).json()
    assert applied["head"] == 2 and len(applied["design"]["parts"]) == 3
    again = client.post(f"{base}/apply", json={"advice": advice["id"], "proposal": 0}, headers=H)
    assert again.status_code == 409  # stale advice is re-checked, not blindly repeated
    ticked = client.post(f"{base}/check", json={"wire": 0, "connected": True}, headers=H).json()
    assert ticked["design"]["wires"][0]["status"] == "confirmed" and ticked["head"] == 2
    back = client.post(f"{base}/restore/1", headers=H).json()
    assert back["head"] == 3 and not back["design"]["parts"]
    assert client.get(f"{base}/export/sheet").status_code == 200

    monkeypatch.setattr(reader, "read", lambda photos, timeout=900: {
        "summary": "s", "could_not_see": [], "photo_advice": [], "wires": [],
        "parts": [{"id": "U1", "type": "arduino_uno", "name": "u"}]})
    jpg = cv2.imencode(".jpg", np.zeros((30, 40, 3), np.uint8))[1].tobytes()
    seen = client.post(f"{base}/photos", files={"photos": ("a.jpg", jpg, "image/jpeg")}, headers=H).json()
    assert seen["photos"] == [0] and seen["head"] == 4
    assert client.delete(base, headers=H).status_code == 200
    assert client.get(base).status_code == 404
