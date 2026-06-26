"""HTTP API. Run: uvicorn circuitsight.server.app:app

The local server: the workbench (with accounts) plus the breadboard research routes, which have
no sign-in, so keep it bound to 127.0.0.1. The hosted app is circuitsight.server.web.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..active import Probe, Session
from ..bench.dataset import make_case
from ..bench.evaluate import observable, physical_leads
from ..board import RAIL_COLUMNS, ROW_Y, strip_of
from ..candidates import Observation
from ..checks import check
from ..circuit import Circuit, Supply
from ..export import to_kicad_netlist, to_spice
from ..measure import BEEP_OHMS
from ..sim import SimulationError, operating_point, transient
from ..vision.infer import ModelsMissing, Recognizer
from ..vision.rectify import BoardNotFound
from . import auth, workbench
from .storage import Store

ROOT = Path(__file__).resolve().parents[2]
MAX_PHOTO_BYTES, MAX_PHOTOS, MAX_PIXELS = 20_000_000, 6, 40_000_000
app = FastAPI(title="CircuitSight", version="0.1.0",
              description="Reconstruct breadboard circuits from photos and verify them by measurement.")


@lru_cache(maxsize=1)
def store() -> Store:
    return Store(Path(os.environ.get("CIRCUITSIGHT_DATA", ROOT / "data" / "app")))


@lru_cache(maxsize=1)
def recognizer() -> Recognizer:
    return Recognizer()


class SupplyIn(BaseModel):
    plus: str = "T+3"
    minus: str = "T-3"
    volts: float = 5.0


class ProbeIn(BaseModel):
    mode: str
    a: list
    b: list


class MeasurementIn(BaseModel):
    probe: ProbeIn
    beep: bool | None = None
    ohms: float | None = None  # resistance mode; null means over-limit / open


class CircuitIn(BaseModel):
    components: list[dict]
    supply: SupplyIn | None = None
    name: str = "circuit"


def parse_circuit(body: CircuitIn) -> Circuit:
    try:
        circuit = Circuit.from_dict(body.model_dump())
        if circuit.supply:
            strip_of(circuit.supply.plus), strip_of(circuit.supply.minus)
            if not math.isfinite(circuit.supply.volts) or abs(circuit.supply.volts) > 60:
                raise ValueError("supply must be within +/-60 V")
        ids = [c.id for c in circuit.components]
        if len(ids) != len(set(ids)) or len(ids) > 100:
            raise ValueError("component ids must be unique (max 100)")
        for c in circuit.components:
            if not c.id.replace("_", "").isalnum():
                raise ValueError("component ids must be alphanumeric")
            if c.value is not None and not (math.isfinite(c.value) and c.value > 0):
                raise ValueError(f"{c.id}: value must be positive")
            if c.attrs.get("color") not in (None, "red", "green", "yellow", "blue", "black", "orange", "white"):
                raise ValueError(f"{c.id}: unknown colour")
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return circuit


def project(pid: str) -> dict:
    data = store().load(pid)
    if data is None:
        raise HTTPException(404, "no such project")
    return data


@lru_cache(maxsize=8)
def _base_session(observation: str, supply: str) -> Session:
    data = json.loads(supply)
    return Session(Observation.from_dict(json.loads(observation)), Supply(**data) if data else None)


def session_of(data: dict) -> Session:
    """Rebuild a session by replaying its measurements (deterministic)."""
    session = _base_session(json.dumps(data["observation"]), json.dumps(data.get("supply"))).fresh()
    for item in data["history"]:
        session.record(Probe.from_dict(item["probe"]), item["reading"])
    return session


def view(pid: str, data: dict, session: Session | None = None) -> dict:
    session = session or session_of(data)
    circuit = Circuit.from_dict(data["edited"]) if data.get("edited") else session.map_hypothesis().circuit
    nxt = session.next_probe("eig")
    suggestion = None
    if nxt and session.confidence() < 0.99:
        suggestion = {**nxt[0].to_dict(), "gain_bits": nxt[1]}
    return {"id": pid, "name": data["name"], "photos": data["photos"], "supply": data["supply"],
            "observation": data["observation"], "history": data["history"],
            "edited": bool(data.get("edited")), "circuit": circuit.to_dict(),
            "summary": session.summary(), "suggestion": suggestion,
            "connections": session.connections(), "issues": check(circuit)}


def _create(name: str, observation: Observation, supply: Supply, photos: list[bytes], extra: dict | None = None) -> dict:
    data = {"name": name[:120], "observation": observation.to_dict(), "supply": vars(supply),
            "history": [], "photos": len(photos), **(extra or {})}
    try:
        session = session_of(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    pid = store().create(data["name"], data)
    for n, blob in enumerate(photos):
        (store().photos / f"{pid}_{n}.jpg").write_bytes(blob)
    return view(pid, data, session)


@app.get("/api/board")
def board() -> dict:
    return {"rows": ROW_Y, "rail_columns": RAIL_COLUMNS, "columns": 63}


@app.get("/api/projects")
def projects() -> list[dict]:
    return store().list()


@app.post("/api/projects")
def create_project(photos: list[UploadFile] = File(...), name: str = Form("Untitled"),
                   plus: str = Form("T+3"), minus: str = Form("T-3"), volts: float = Form(5.0),
                   corners: str | None = Form(None)) -> dict:
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(413, f"at most {MAX_PHOTOS} photos")
    supply = Supply(plus, minus, volts)
    parse_circuit(CircuitIn(components=[], supply=SupplyIn(**vars(supply))))
    images, blobs = [], []
    for upload in photos:
        blob = upload.file.read(MAX_PHOTO_BYTES + 1)
        if len(blob) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "photo larger than 20 MB")
        image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.shape[0] * image.shape[1] > MAX_PIXELS:
            raise HTTPException(415, f"{upload.filename}: not a supported image")
        images.append(image)
        blobs.append(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes())
    try:
        manual = json.loads(corners) if corners else None
        if manual is not None:
            manual = [None if c is None else np.asarray(c, float).reshape(4, 2).tolist() for c in manual]
        observation, _ = recognizer().observe(images, manual)
    except BoardNotFound as exc:
        raise HTTPException(422, f"board not found: {exc}") from exc
    except ModelsMissing as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, f"bad corners: {exc}") from exc
    if not observation.parts:
        raise HTTPException(422, "no components detected")
    return _create(name, observation, supply, blobs)


@app.post("/api/demo")
def demo(index: int = 0, split: str = "ambiguous") -> dict:
    """A rendered board with known ground truth, so readings can be simulated."""
    if split not in ("standard", "ambiguous", "occlusion", "unfamiliar") or not 0 <= index < 10_000:
        raise HTTPException(422, "unknown demo case")
    circuit, photos, record = make_case(split, index)
    circuit = observable(circuit)
    try:
        observation, _ = recognizer().observe(photos)
    except ModelsMissing as exc:
        raise HTTPException(503, str(exc)) from exc
    blobs = [cv2.imencode(".jpg", p)[1].tobytes() for p in photos]
    return _create(f"Demo: {split} #{index} (rendered)", observation, circuit.supply, blobs,
                   {"truth": circuit.to_dict(),
                    "leads": [[*k, h] for k, h in physical_leads(observation, circuit, record["views"][0]).items()]})


@app.get("/api/projects/{pid}")
def get_project(pid: str) -> dict:
    return view(pid, project(pid))


@app.delete("/api/projects/{pid}")
def delete_project(pid: str) -> dict:
    project(pid)
    store().delete(pid)
    return {"ok": True}


@app.get("/api/projects/{pid}/photos/{n}")
def photo(pid: str, n: int):
    if not 0 <= n < project(pid)["photos"]:
        raise HTTPException(404, "no such photo")
    return FileResponse(store().photos / f"{pid}_{n}.jpg", media_type="image/jpeg")


@app.post("/api/projects/{pid}/measurements")
def measure(pid: str, body: MeasurementIn) -> dict:
    with store().lock:
        data = project(pid)
        session = session_of(data)
        probe = Probe(body.probe.mode, tuple(body.probe.a), tuple(body.probe.b))
        if probe.mode not in ("continuity", "resistance") or not {probe.a, probe.b} <= set(session.points):
            raise HTTPException(422, "unknown probe")
        if probe.mode == "continuity":
            if body.beep is None:
                raise HTTPException(422, "continuity needs beep true/false")
            reading = body.beep
        else:
            reading = body.ohms
        try:
            session.record(probe, reading)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        data["history"].append({"probe": probe.to_dict(), "reading": reading})
        data.pop("edited", None)
        store().save(pid, data)
    return view(pid, data, session)


@app.delete("/api/projects/{pid}/measurements/last")
def undo(pid: str) -> dict:
    with store().lock:
        data = project(pid)
        if data["history"]:
            data["history"].pop()
            store().save(pid, data)
    return view(pid, data)


@app.get("/api/projects/{pid}/simulated-reading")
def simulated_reading(pid: str) -> dict:
    """Demo projects only: what a meter would read for the suggested probe."""
    data = project(pid)
    if "truth" not in data:
        raise HTTPException(404, "only demo projects have a ground truth")
    session = session_of(data)
    nxt = session.next_probe("eig")
    if not nxt:
        raise HTTPException(409, "no informative measurement left")
    leads = {(part, t): hole for part, t, hole in data["leads"]}
    value = session.predicted(Circuit.from_dict(data["truth"]), nxt[0], leads)
    if nxt[0].mode == "continuity":
        return {"beep": bool(value), "ohms": None}
    return {"beep": None, "ohms": None if math.isinf(value) else (0.0 if value < BEEP_OHMS else round(value, 1))}


@app.put("/api/projects/{pid}/circuit")
def edit_circuit(pid: str, body: CircuitIn) -> dict:
    """Store a hand-edited schematic. It is the user's claim, not verified."""
    circuit = parse_circuit(body)
    with store().lock:
        data = project(pid)
        data["edited"] = circuit.to_dict()
        store().save(pid, data)
    return view(pid, data)


@app.delete("/api/projects/{pid}/circuit")
def discard_edit(pid: str) -> dict:
    with store().lock:
        data = project(pid)
        data.pop("edited", None)
        store().save(pid, data)
    return view(pid, data)


def current_circuit(pid: str) -> Circuit:
    data = project(pid)
    if data.get("edited"):
        return Circuit.from_dict(data["edited"])
    return session_of(data).map_hypothesis().circuit


@app.get("/api/projects/{pid}/simulate")
def simulate(pid: str, analysis: str = "op", duration: float = 0.05) -> dict:
    circuit = current_circuit(pid)
    try:
        return transient(circuit, duration) if analysis == "tran" else operating_point(circuit)
    except SimulationError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/projects/{pid}/export/{fmt}", response_class=PlainTextResponse)
def export(pid: str, fmt: str):
    circuit = current_circuit(pid)
    if fmt == "spice":
        text, warnings = to_spice(circuit)
        title, rest = text.split("\n", 1)  # SPICE treats line 1 as the title
        text = "\n".join([title, *(f"* WARNING: {w}" for w in warnings), rest])
        name = "circuit.cir"
    elif fmt == "kicad":
        text, name = to_kicad_netlist(circuit), "circuit.net"
    elif fmt == "json":
        text, name = json.dumps(circuit.to_dict(), indent=2), "circuit.json"
    else:
        raise HTTPException(404, "formats: spice, kicad, json")
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="{name}"'})


app.include_router(auth.router)
app.include_router(workbench.router)

if (ROOT / "frontend" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True), name="ui")
