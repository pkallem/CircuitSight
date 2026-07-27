import pytest

from circuitsight.anycircuit import boards, design
from circuitsight.server.web import app
from circuitsight.workspace import analysis, firmware, ops
from conftest import HEADERS
from test_workbench import link, op


def build(board, parts, *wires):
    made = [op("add_part", id="U1", type=board)] + [op("add_part", id=i, type=t, value=v) for i, t, v in parts]
    return ops.apply(ops.empty(), made + [link(*w.split()) for w in wires])


def messages(d):
    return " | ".join(f["message"] for f in analysis.full_check(d))


@pytest.mark.parametrize("board", list(boards.BOARDS))
def test_every_board_has_a_usable_profile(board):
    b = boards.BOARDS[board]
    assert b["signals"] and b["logic"] in (3.3, 5) and b["ma"][0] <= b["ma"][1] and b["sources"]
    assert set(b["left"] + b["right"]) <= set(b["pins"]) and "GND" in b["pins"]


def test_pin_spellings():
    assert boards.pin("arduino_uno", "~9") == "D9" and boards.pin("esp32_devkitc_38", "GPIO5") == "IO5"
    assert boards.pin("raspberry_pi_pico", "gnd") == "GND" and boards.pin("nodemcu_v3", "GPIO5") == "D1"


def test_five_volt_echo_into_a_3v3_board_is_an_error():
    d = build("esp32_devkitc_38", [("S1", "hc_sr04_ultrasonic", "")],
              "U1.5V S1.VCC", "U1.GND S1.GND", "U1.IO5 S1.TRIG", "U1.IO18 S1.ECHO")
    assert "can output 5 V" in messages(d)
    assert "can output 5 V" not in messages(build("arduino_uno", [("S1", "hc_sr04_ultrasonic", "")],
                                                  "U1.5V S1.VCC", "U1.GND S1.GND", "U1.D5 S1.TRIG", "U1.D6 S1.ECHO"))


def test_overvoltage_on_a_3v3_only_part():
    d = build("arduino_uno", [("M1", "rc522_rfid", "")], "U1.5V M1.3V3", "U1.GND M1.GND")
    assert "takes at most 3.3 V" in messages(d)


def test_current_and_firmware_follow_the_board():
    d = build("raspberry_pi_pico", [("R1", "resistor", "330"), ("D1", "led", "red")],
              "U1.GP15 R1.1", "R1.2 D1.A", "D1.K U1.GND")
    rows = {r["part"]: r for r in analysis.report(d)["rows"]}
    assert 2 < rows["D1"]["mA"] < 5  # 3.3 V, not 5 V
    assert firmware.check(d, "const int LED = 15; void f(){pinMode(LED, OUTPUT);}") == []
    assert "uses GP14" in firmware.check(d, "void f(){digitalWrite(14, 1);}")[0]


def test_parts_can_be_placed_changed_and_removed_by_hand(signed_in):
    client = signed_in(app)
    library = client.get("/api/bench/library").json()
    assert len(library["boards"]) == 23 and len(library["parts"]) > 90
    base = "/api/bench/" + client.post("/api/bench", json={"board": "xiao_rp2040"}, headers=HEADERS).json()["project"]["id"]
    made = client.post(f"{base}/parts", json={"type": "resistor"}, headers=HEADERS).json()
    assert made["design"]["parts"][0]["id"] == "R1"
    assert client.patch(f"{base}/parts/R1", json={"value": "1k"}, headers=HEADERS).json()["design"]["parts"][0]["value"] == "1k"
    assert client.delete(f"{base}/parts/R1", headers=HEADERS).json()["design"]["parts"] == []
    assert client.post(f"{base}/parts", json={"type": "warp_drive"}, headers=HEADERS).status_code == 422
