<p align="center">
  <img src="docs/demo/banner.png" alt="CircuitSight: wire it on screen, catch the mistake before the smoke" width="100%">
</p>

<p align="center">
  <a href="https://circuitsight.vercel.app"><img alt="Live app" src="https://img.shields.io/badge/Live_app-0a0a0a?style=for-the-badge&logo=vercel&logoColor=white"></a>
  <img alt="23 boards" src="https://img.shields.io/badge/23_boards-2563eb?style=for-the-badge">
  <img alt="100 parts" src="https://img.shields.io/badge/100_parts-16a34a?style=for-the-badge">
  <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License_MIT-d97706?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="https://circuitsight.vercel.app"><b>Open the app</b></a> ·
  <a href="#features">Features</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#deploy">Deploy</a>
</p>

<p align="center">
  <img src="docs/demo/walkthrough.gif" alt="Walkthrough: projects, editor, previewing a fix, power, adding parts, build mode, archive" width="100%">
</p>

CircuitSight is a workbench for electronics projects. Say what you want to build, or photograph
what you already wired. Get a diagram you can edit, checks that know your board's limits, build
steps, firmware, and a record of everything you have made.

## Features

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/demo/04-preview.png" alt="Catches it before you power up">
<h3>Catches it before you power up</h3>
<p>A 5 V sensor output into a 3.3 V ESP32 pin gets flagged. The assistant proposes a divider, and you preview it on the mat before applying.</p>
</td>
<td width="50%" valign="top">
<img src="docs/demo/08-build.png" alt="Builds one wire at a time">
<h3>Builds one wire at a time</h3>
<p>Each connection is highlighted in turn. Tick it off and move on.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/demo/07-parts.png" alt="Real boards, real kit parts">
<h3>Real boards, real kit parts</h3>
<p>Search about 100 sensors, displays, motors, drivers and modules, and wire them by clicking two pins.</p>
</td>
<td width="50%" valign="top">
<img src="docs/demo/09-archive.png" alt="An archive you can search">
<h3>An archive you can search</h3>
<p>Photos, dates, tags, notes and wiring for every build, searchable by part.</p>
</td>
</tr>
</table>

| | |
|---|---|
| **Photo to diagram** | Upload photos of a build and get an editable schematic, with unsure wires marked as unsure |
| **Live simulation** | Switch on the power and see currents and LED brightness |
| **Firmware check** | Compares the pins your sketch uses with the pins you wired |
| **Assistant** | Draft, review, simplify, compare trade-offs, plan the build. Every change is typed, re-checked in code, and waits for you |
| **Exports** | KiCad netlist, SVG diagram, build sheet |

<details>
<summary><b>Supported boards</b></summary>

| Family | Boards |
|---|---|
| **Arduino** | Arduino Uno R3, Arduino Uno R4 Minima, Arduino Uno R4 WiFi, Arduino Nano, Arduino Nano ESP32, Arduino Mega 2560 Rev3, Arduino Leonardo, SparkFun Pro Micro (5V/16MHz) |
| **Espressif** | ESP32-DevKitC V4 (WROOM-32, 38 pin), ESP32 DevKit V1 DOIT (WROOM-32, 30 pin), ESP32-S3-DevKitC-1 v1.1, ESP32-C3-DevKitM-1, ESP32-C3 SuperMini, NodeMCU v3 (LoLin, ESP8266), Wemos/LOLIN D1 mini |
| **Raspberry Pi** | Raspberry Pi Pico, Raspberry Pi Pico W, Raspberry Pi Pico 2 |
| **Others** | STM32F103C8T6 Blue Pill, Teensy 4.0, BBC micro:bit v2, Seeed XIAO RP2040, Seeed XIAO ESP32C3 |

</details>

## Built with

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white">
  <img alt="Vite" src="https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white">
  <img alt="NumPy" src="https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white">
  <img alt="OpenCV" src="https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white">
  <img alt="Vercel" src="https://img.shields.io/badge/Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white">

</p>

## Quick start

Needs Python 3.11+ and Node 20+.

```sh
uv venv && uv pip install -e ".[local]"
(cd frontend && npm install && npm run build)
.venv/bin/uvicorn circuitsight.server.app:app     # http://127.0.0.1:8000
```

The assistant and photo reading need `ANTHROPIC_API_KEY` or a signed-in `claude` CLI. Everything
else works without them.

## How it works

```mermaid
flowchart LR
  A([Objective or photos]) --> B[Model proposes<br/>typed edits]
  U([You, on the mat]) --> D
  B --> C{Checks in code<br/>rules · DC solver · pins}
  C --> P[Preview]
  P -->|apply| D[(Design<br/>with full history)]
  D --> C
  D --> E([Build steps · firmware<br/>KiCad · SVG · archive])
```

The model never edits your design directly. It proposes operations such as *add a resistor* or
*connect these pins*; they are applied to a copy, checked, and shown to you.

```
frontend/              React + TypeScript, the mat is SVG
circuitsight/
  server/              FastAPI: accounts, projects, archive
  workspace/           typed edits, DC solver, wiring rules, firmware check, storage
  anycircuit/          part library, board profiles, photo reading
  data/                boards.json (with sources), parts.json
  vision/ bench/       breadboard research mode
```

## Deploy

Import the repository into Vercel, add a Postgres database (Neon from the Marketplace sets
`DATABASE_URL`), add `ANTHROPIC_API_KEY`, and deploy.

<details>
<summary><b>Environment variables</b></summary>

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | none (required on Vercel) | accounts, projects, photos |
| `ANTHROPIC_API_KEY` | none | assistant and photo reading |
| `CIRCUITSIGHT_DAILY_LIMIT` | 20 | AI requests per account per day |
| `CIRCUITSIGHT_DAILY_TOTAL` | 100 | AI requests across all accounts per day |
| `CIRCUITSIGHT_INVITE_CODE` | none | if set, sign-up requires it |
| `CIRCUITSIGHT_SIGNUPS` | on | `off` closes sign-up |
| `CIRCUITSIGHT_MODEL` | `claude-opus-5-6` | model used |

</details>

Photos and project text are processed by Anthropic's models when you use the assistant or photo
reading. Tell your users this if you host it for others.

## Limits

- Passing the checks does not prove a circuit works. Sensors, displays, transistors and chips are
  not simulated, and firmware is matched against the wiring, not compiled.
- Board and part data come from manufacturer and vendor pages. Some values could not be confirmed
  (several current limits are conservative assumptions) and pin order on three-pin modules varies
  by maker. Check the part in your hand.
- Photo reading has been scored on only ten public tutorial photos and can be wrong about which pin
  a wire is in.
- No password reset or email verification.
- Not for mains or high voltage.

## More

[Projects and the editor](docs/workbench.md) · [Photo reading](docs/any_circuit.md) ·
[Breadboard research, benchmark and manuscript](docs/breadboard_research.md)

```sh
uv pip install -e ".[dev,lab]" && .venv/bin/pytest
```

---

<p align="center">MIT licensed · built for people who would rather not release the magic smoke</p>
