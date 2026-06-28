# API reference

## Python SDK
| Object | Purpose |
|---|---|
| `Circuit`, `Component(id, kind, pins, value, attrs)`, `Supply(plus, minus, volts)` | Circuit on an 830-point board. LED/diode pins are (anode, cathode). |
| `graph.net_map`, `graph.electrical_graph`, `graph.same_netlist(a, b)` | Nets, and netlist equivalence independent of hole choice. |
| `vision.infer.Recognizer().observe(images, corners=None)` | BGR arrays → `(Observation, per-view info)`. |
| `candidates.Observation`, `candidates.generate(obs, supply, k)` | Per-lead hole probabilities, values, polarity, wire swaps → K best circuits. |
| `active.Session(obs, supply)` | `next_probe(strategy)`, `record(probe, reading)`, `confidence()`, `connections()`, `indistinguishable()`, `map_hypothesis()`. |
| `export.to_spice`, `export.to_kicad_netlist` | SPICE deck (with warnings for assumed values) and KiCad netlist. |
| `sim.operating_point`, `sim.transient` | ngspice. |
| `checks.check(circuit)` | Shorts, floating leads, polarity and rating problems. |

Runnable example: [`examples/sdk_quickstart.py`](../examples/sdk_quickstart.py).

## HTTP
Interactive OpenAPI docs are served at `http://127.0.0.1:8000/docs`. There is no authentication:
keep the server on 127.0.0.1.

| Method and path | Purpose |
|---|---|
| `GET /api/board` | Board layout |
| `GET /api/projects`, `POST /api/projects` | List; create from 1–6 photos (multipart: `photos`, `name`, `plus`, `minus`, `volts`, optional `corners`) |
| `POST /api/demo?index=&split=` | Project from a rendered board with known truth |
| `GET`/`DELETE /api/projects/{id}` | Read or delete |
| `GET /api/projects/{id}/photos/{n}` | Stored photo |
| `POST /api/projects/{id}/measurements` | `{"probe": {mode, a, b}, "beep": bool}` or `{"probe": …, "ohms": number\|null}` |
| `DELETE /api/projects/{id}/measurements/last` | Undo |
| `GET /api/projects/{id}/simulated-reading` | Demo projects only |
| `PUT`/`DELETE /api/projects/{id}/circuit` | Store or discard a hand edit (marked unverified) |
| `GET /api/projects/{id}/simulate?analysis=op\|tran&duration=` | Simulation |
| `GET /api/projects/{id}/export/{spice\|kicad\|json}` | Export |

`corners` is a JSON array with one entry per photo: `null`, or four `[x, y]` board corners,
top-left first (top = the edge with the first rail pair, column 1 on the left), clockwise.
