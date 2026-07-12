"""Does an Arduino sketch use the pins the design actually wires? A static, approximate check."""
from __future__ import annotations

import re

from ..anycircuit import boards as B
from ..anycircuit import design as D

_TOKEN = r"[A-Za-z_]\w*|\d+"


def used_pins(code: str, board: str = "arduino_uno") -> tuple[dict[str, set[str]], bool]:
    """(pin -> how the sketch uses it, whether some pin argument could not be worked out)."""
    profile = B.BOARDS[board]
    code = re.sub(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])'", " ", code, flags=re.S)
    names: dict[str, str] = {}
    for name, value in re.findall(r"#define\s+(\w+)\s+\(?\s*([A-Z]{0,2}\d+)\b", code):
        names[name] = value
    for declaration in re.findall(r"\b(?:int|byte|uint8_t)\s+(\w+\s*=[^;{}()]*);", code):
        for name, value in re.findall(r"(\w+)\s*=\s*([A-Z]{0,2}\d+)\b", declaration):
            names[name] = value

    uses: dict[str, set[str]] = {}
    unresolved = False

    def mark(token: str, how: str):
        nonlocal unresolved
        token = re.sub(r"digitalPinToInterrupt\s*\(\s*", "", token.strip())
        value = names.get(token, profile["led"] or token if token == "LED_BUILTIN" else token)
        if how == "analog" and re.fullmatch(r"[0-5]", value) and f"A{value}" in profile["analog"]:
            value = f"A{value}"
        label = profile["code"].get(value) or (value if value in profile["pins"] else None)
        if label:
            uses.setdefault(label, set()).add(how)
        elif token and token != "-1" and names.get(token) is None and not value.isdigit():
            unresolved = True  # a variable, array element or expression

    arg = r"\s*\(\s*((?:digitalPinToInterrupt\s*\(\s*)?[\w\[\]+\-]+)"
    for token, mode in re.findall(r"pinMode" + arg + r"\s*,\s*(\w+)", code):
        mark(token, "out" if mode == "OUTPUT" else "in")
    for call, how in (("digitalWrite", "out"), ("digitalRead", "in"), ("analogRead", "analog"),
                      ("analogWrite", "pwm"), ("tone", "out"), ("pulseIn", "in"), (r"\.attach", "out"),
                      ("attachInterrupt", "in")):
        for token in re.findall(r"(?<![A-Za-z_])" + call + arg if call[0] != "\\" else call + arg, code):
            mark(token, how)
    for data, clock in re.findall(r"shift(?:Out|In)\s*\(\s*(\w+)\s*,\s*(\w+)", code):
        mark(data, "library"), mark(clock, "library")
    libraries = r"\b(LiquidCrystal|SoftwareSerial|Adafruit_ST7735|Adafruit_NeoPixel|DHT|OneWire|NewPing)\s+\w+\s*\(([^)]*)\)"
    for library, args in re.findall(libraries, code):
        tokens = [t.strip() for t in args.split(",")]
        keep = {"Adafruit_NeoPixel": tokens[1:2], "DHT": tokens[:1], "NewPing": tokens[:2]}.get(library, tokens)
        for token in keep:
            mark(token, "library")
    if re.search(r"#include\s*<(SPI|Adafruit_ST7735)\.h>", code):
        for token in ("11", "12", "13"):
            mark(token, "library")
    return uses, unresolved


def check(design: dict, code: str) -> list[str]:
    controllers = {p["id"]: p["type"] for p in design["parts"] if B.is_board(p["type"])}
    if not controllers or not code.strip():
        return []
    wired: dict[str, list] = {}
    for net in D.nets(design):
        others = [(p, pin) for p, pin in net if p not in controllers]
        for p, pin in net:
            if p in controllers and pin in B.BOARDS[controllers[p]]["signals"]:
                wired[pin] = others
    board = next(iter(controllers.values()))
    profile = B.BOARDS[board]
    uses, unresolved = used_pins(code, board)
    problems = [f"The code uses {p}, but nothing is wired to it" for p in sorted(uses) if p not in wired and p != profile["led"] and uses[p] != {"library"}]
    i2c = "Wire." in code or "Wire.h" in code
    for p, others in sorted(wired.items()):
        if p not in uses and others and not unresolved and not (i2c and p in (*profile["i2c"].values(), "SDA", "SCL")):
            problems.append(f"{p} is wired but the code never uses it")
    types = {p["id"]: p["type"] for p in design["parts"]}
    for p, how in sorted(uses.items()):
        if "analog" in how and p not in profile["analog"]:
            problems.append(f"analogRead on {p}, which is not an analog pin")
        if "pwm" in how and p not in profile["pwm"]:
            problems.append(f"analogWrite on {p}, which has no PWM (use {', '.join(profile['pwm'][:8])})")
        for part, pin in wired.get(p, []):
            if "out" in how and "in" not in how and (pin in ("ECHO", "AO", "DO")) and types.get(part) != "other":
                problems.append(f"{p} is driven as an output but is wired to {part}.{pin}, which is an output")
    return problems
