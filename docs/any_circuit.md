# Reading photos of any circuit

A multimodal model reads the photos; deterministic code checks the claims, draws the diagram
and decides what to ask you. It covers circuits the breadboard detector cannot: Arduinos, sensor
modules, displays, chips and loose wiring.

## How it works
1. Two independent reads of the same photos (whole image plus four enlarged crops).
2. Parts are matched between reads; each connection is marked **agreed** (shown as "read twice"),
   **disputed**, **guessed** or **single**. A claim that contradicts the first read is kept as an
   alternative, outside the netlist.
3. Rules check for supply shorts, pins that do not exist, unpowered modules, LEDs without a series
   resistor, dangling parts and controller pins tied together.
4. You are asked to check the least settled connections. Only you can make one **confirmed**.

## Backends
- `claude` CLI (default when no API key is set): uses your existing sign-in and its usage limits.
  The model can only read files in a temporary folder, since photos may contain hostile text.
- Anthropic SDK (installed by `pip install -e .`, then `ant auth login` or `ANTHROPIC_API_KEY`).
  **This path has not been run.**

Set `CIRCUITSIGHT_LLM=cli|api` and `CIRCUITSIGHT_MODEL` to override. Photos are sent to Anthropic.

## MCP
    claude mcp add circuitsight -- "$PWD/.venv/bin/python" -m circuitsight.mcp_server

The MCP client reads the photos itself and calls `check_circuit` and `draw_diagram`.

## First trial on real photos (December 2026)
Five openly licensed photos, `claude-opus-5-6` through the CLI. **There is no ground truth**, so
there are no accuracy figures; the notes are a visual check by the AI that built this.

| Photo | What happened |
|---|---|
| 15, Uno + piezo + LED | Four connections, all read twice; consistent with the photo. Flagged the missing LED resistor. |
| 43, Uno + ultrasonic + LED + battery | Plausible overall. TRIG versus ECHO is not visible and differed between runs. One wire sits between D2 and D1; both reads said D2. |
| 14, Nano + SPI display + I2C sensor | Eleven connections read twice. Display pin names are inferred from the usual layout, not seen. |
| 10, sound-triggered flash | Partial. Many guessed or disputed links and several parts left unconnected. |
| 30, dense Nixie build | Named the main blocks, could follow very little, and warned of high voltage. |

The old breadboard detector found nothing usable on these (for example 27 "resistors" on photo 43).
Each read took 25 to 70 seconds, and the CLI reported about US$0.15 to 0.25 per read (two per
photo).

## Scored test: ten tutorial photos (December 2026)
Public tutorials with a real photo and published wiring. The reader saw only the image. Score is
over pairs of pins that share a net, so large nets weigh more.

| | As run | With LCD pin names translated |
|---|---|---|
| Drawn connections that are correct | 60% | 91% |
| Published connections found | 62% | 93% |
| "Read twice" connections that are correct | 69% | 98% |
| Parts found | 100% | 100% |
| Circuits exactly right | 5 of 10 | 5 of 10 |

The second column maps the datasheet names the reader used (RS, E, D4...) to the answer key's
pins 1-16. That change was made after seeing the results.

The five imperfect circuits: the LCD (all 35 found, plus an extra name for ground); one wire
given as D10 where the page says D11, and one VIN where it says 5V (both read twice, and not
resolvable by eye); one missed signal wire; three missed signal wires.

**Why this likely flatters the tool:** these are popular tutorials the model may have seen in
training, most are neat studio photos of standard wiring, and several answers can be guessed
from convention. It is not evidence about your own untidy board. Answer keys were assembled by an
AI agent from the pages, a few with parts of the wiring off-frame. Run it again with
`python -m circuitsight.anycircuit.score data/truthset` (the images are kept locally only).

## Limits
- "Read twice" is not proof. Two reads by one model share habits and conventions.
- Model certainty is not calibrated, so there are no probabilities in this mode.
- Hidden wiring, unlabelled modules and dense builds cannot be recovered from a photo.
- The part library is small; anything else is type "other" and gets fewer checks.
- No simulation or SPICE/KiCad export from this mode yet.

## Photos used (not included in the repository)
| # | Title | Creator | Licence |
|---|---|---|---|
| 10 | [Sound Sensor Flash Trigger Circuit with Arduino](https://www.flickr.com/photos/78607393@N00/4536114478) | sanjibm | CC BY-NC 2.0 |
| 14 | [ILI9163 1.44' LCD and HTU21D sensor](https://www.flickr.com/photos/42537987@N07/24297802143) | Mortymore | CC BY 2.0 |
| 15 | [Arduino - simple piezo](https://www.flickr.com/photos/24232779@N00/390676595) | patrick h. lauke | CC BY-NC-ND 2.0 |
| 30 | [Nixie Temperature Sensor prototype](https://www.flickr.com/photos/55706193@N00/16336814526) | Sascha Grant | CC BY-NC-ND 2.0 |
| 43 | [Arduino Ultrasonic proximity sensor](https://www.flickr.com/photos/9898876@N06/3713476148) | Lucky Larry | CC BY-NC 2.0 |
