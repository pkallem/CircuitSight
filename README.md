# CircuitSight

A workbench for electronics projects: design a circuit on a virtual mat, check it before you power
it, get build steps and firmware, and keep an archive of what you have made.

![Walkthrough](docs/demo/walkthrough.gif)

## What it does

**Start from an objective or a photo.** Say what you want to build and on which board, or add
photos of something already wired.

**Check before you power it.** Wiring rules and a DC simulation know each board's voltage and pin
limits. Below, a 5 V sensor output into a 3.3 V ESP32 pin is flagged, and the assistant proposes a
divider. You preview the change on the mat before applying it.

![Previewing a proposed fix](docs/demo/04-preview.png)

**Ask for help that is checked.** Draft, review, simplify, compare trade-offs, or get a build plan.
Proposals are typed edits that are re-checked in code; nothing changes until you apply it.

**Build one wire at a time,** with each connection highlighted.

![Build mode](docs/demo/08-build.png)

**Keep a record.** The archive holds photos, dates, tags, notes and wiring, searchable by part.

![Archive](docs/demo/09-archive.png)

| Included | |
|---|---|
| Boards | 23: Arduino Uno R3 and R4, Nano, Mega, Leonardo, Pro Micro, Nano ESP32; ESP32, ESP32-S3, ESP32-C3, ESP8266 boards; Raspberry Pi Pico, Pico W, Pico 2; Blue Pill, Teensy 4.0, micro:bit, XIAO |
| Parts | about 100 sensors, displays, motors, drivers, chips and modules from common starter kits |
| Accounts | email and password, private projects, daily limits on AI requests |

## Run it locally

Python 3.11+ and Node 20+.

```sh
uv venv && uv pip install -e ".[local]"
(cd frontend && npm install && npm run build)
.venv/bin/uvicorn circuitsight.server.app:app     # http://127.0.0.1:8000
```

The assistant and photo reading need either `ANTHROPIC_API_KEY` or a signed-in `claude` CLI.
Everything else works without them.

## Deploy to Vercel

1. Import the repository into Vercel.
2. Add a Postgres database (for example Neon, from the Vercel Marketplace). It sets `DATABASE_URL`.
3. Add `ANTHROPIC_API_KEY` in the project's environment variables.
4. Deploy.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | none (required on Vercel) | accounts, projects, photos |
| `ANTHROPIC_API_KEY` | none | assistant and photo reading |
| `CIRCUITSIGHT_DAILY_LIMIT` | 20 | AI requests per account per day |
| `CIRCUITSIGHT_DAILY_TOTAL` | 100 | AI requests across all accounts per day |
| `CIRCUITSIGHT_INVITE_CODE` | none | if set, sign-up requires it |
| `CIRCUITSIGHT_SIGNUPS` | on | `off` closes sign-up |
| `CIRCUITSIGHT_MODEL` | `claude-opus-5-6` | model used |

## How it is built

```
frontend/              React + TypeScript (the mat is SVG)
circuitsight/
  server/              FastAPI: accounts, projects, archive
  workspace/           typed edits, DC solver, wiring rules, firmware pin check, storage
  anycircuit/          part library, board profiles, photo reading
  data/                boards.json (with sources), parts.json
  vision/ bench/ ...   breadboard research mode
```

Photos and project text are processed by Anthropic's models when you use the assistant or photo
reading. Tell your users this if you host it for others.

## Limits

- Passing the checks does not prove a circuit works. Sensors, displays, transistors and chips are
  not simulated, and firmware is matched against the wiring, not compiled.
- Board and part data were compiled from manufacturer and vendor pages. Some values could not be
  confirmed (current limits for several boards are conservative assumptions) and pin order on
  three-pin modules varies by maker. Check the part in your hand.
- Photo reading has been scored on only ten public tutorial photos and can be wrong about which
  pin a wire is in.
- No password reset or email verification.
- Not for mains or high voltage.

## Development

```sh
uv pip install -e ".[dev,lab]" && .venv/bin/pytest
```

The research side (measurement-driven breadboard reconstruction, benchmark and manuscript) is
described in [docs/breadboard_research.md](docs/breadboard_research.md). See also
[projects and the editor](docs/workbench.md) and [photo reading](docs/any_circuit.md).

## Licence
MIT
