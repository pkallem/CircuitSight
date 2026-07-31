# Breadboard research mode

A research prototype that reconstructs a breadboard from photos and settles what the photo could
not by choosing meter readings. It runs locally at `/#lab`; it is not part of the hosted app. Every
number below comes from simulation, and the detector fails on real photos.

## Breadboard mode: what works

| Area | Supported | Not yet |
|---|---|---|
| Board | 830-point layout, orientation from rail stripes, manual corners | other sizes, split power rails |
| Vision | resistors (with colour-band value), LEDs (with polarity), ceramic capacitors, jumper wires, multi-photo fusion | transistors, ICs, diodes, switches, capacitor values, real-photo training |
| Electrical model | R, C, LED, diode, wire, switch, one DC supply | other parts |
| Outputs | SPICE deck, KiCad netlist, JSON | KiCad schematic file; KiCad import is untested |
| Simulation | ngspice DC operating point and power-on transient | |

## Install (macOS, Apple Silicon)

Needs Python 3.11+, Node 20+ and ngspice.

```sh
brew install ngspice
uv venv && uv pip install -e ".[dev,lab]"
(cd frontend && npm install && npm run build)

# Model weights are not committed. Training takes about half an hour on an M6 (GPU).
.venv/bin/python -m circuitsight.vision.train
.venv/bin/python -m circuitsight.bench.evaluate calibrate --cases 200

.venv/bin/uvicorn circuitsight.server.app:app      # open http://127.0.0.1:8000/#lab
```

Press **Demo board** to try it on a rendered board; demo projects can supply simulated readings.
For frontend development run `npm run dev` in `frontend/` beside the server.

Try the SDK without training anything:

```sh
.venv/bin/python examples/sdk_quickstart.py
```

## Using it on a real board

1. Photograph the whole board against a darker surface; take two or three angles without moving anything.
2. State where your supply connects (`+ hole`, `− hole`). It is not detected.
3. **Disconnect power and discharge capacitors** before measuring. Use the resistance or
   continuity range, not diode-test mode.
4. Follow the suggested probes. Check the schematic, and edit it if the parts were misread.

A confidence of 95% or 99% is relative to the candidates and the model. It is a probability, not a
proof, and it can be wrong when vision has badly misread something.

## Architecture

```mermaid
flowchart LR
  P[Photos] --> R[Rectify board<br/>OpenCV]
  R --> D[Keypoint detector +<br/>value classifier<br/>PyTorch]
  D --> F[Multi-view fusion<br/>lead · value · pairing probabilities]
  F --> C[K-best candidate circuits<br/>constraints + netlist classes]
  C --> A[Choose probe<br/>information gain]
  A --> M([You measure])
  M --> B[Bayes update] --> A
  B --> G[NetworkX netlist<br/>with provenance]
  G --> S[ngspice · checks]
  G --> E[SPICE · KiCad · JSON]
```

```
circuitsight/        SDK: board, circuit, graph, export, sim, checks
  candidates.py      uncertain observations → candidate circuits
  active.py          measurement selection, Bayes update, provenance
  vision/            renderer, rectification, detector, training, inference
  bench/             benchmark generation and experiments
  server/            FastAPI + SQLite
frontend/            React + TypeScript
```

## Results

All simulated: rendered boards, simulated meter, 100 boards per row, one photo each. Verification
picks probes by information gain; the last three columns are the mean number of readings until it
stops (95% confidence, nothing useful left to measure, or 30 readings).

| Split | Exact netlist, photo only | After verification | Info gain | Random probe | Lowest confidence first |
|---|---|---|---|---|---|
| standard | 93% | 97% | 1.5 | 3.6 | 3.8 |
| ambiguous (parallax, blur) | 72% | 98% | 2.4 | 5.7 | 5.9 |
| occlusion | 75% | 81% | 2.3 | 4.8 | 4.7 |
| unfamiliar topologies | 48% | 61% | 3.2 | 6.7 | 6.6 |

**The confidence figure fails when vision has missed something.** On the unfamiliar split the app
reached 95% confidence on 95% of boards but was right on 61%. In 39 of 100 the true circuit was not
among the candidates, and no reading can recover that. The coverage warning appeared on only 1 of
those 39. Most of these are capacitors spanning 13 or more columns, which the detector never saw in
training (1 of 37 matched). Always compare the schematic with your board.

With heavier injected ambiguity (no detector, 200 boards), netlist-level information gain needed
5.3 readings against 6.3 for EC², 10.7 for random and 14.6 for lowest confidence first. On real
detector output the informed rules (information gain, EC², even split) are close to tied.

Full tables, including miscalibration and candidate-budget ablations: [docs/results.md](results.md).

## Documentation
- [Methodology and threats to validity](methodology.md)
- [Results](results.md)
- [Literature review](literature_review.md)
- [Manuscript draft](../paper/manuscript.md)
- [API reference](api.md)

## Reproducing

```sh
.venv/bin/pytest
./scripts/reproduce.sh     # train, calibrate, all experiments, benchmark images (~430 MB), report
```

Benchmark cases are generated from `(split, index)` seeds. Training on the Apple GPU is not
bit-for-bit deterministic, so retrained weights will give slightly different vision numbers.

