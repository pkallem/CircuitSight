"""HTTP routes for the workbench. Every project belongs to one account.

Photo reading and agents send the photos or project text to the model provider.
"""
from __future__ import annotations

import logging

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from ..anycircuit import boards, design, diagram, reader
from ..workspace import agents, analysis, export, ops
from .auth import allow_ai, current_user, guard
from .deps import bench

log = logging.getLogger("circuitsight")


def owned(pid: str, user: dict = Depends(current_user)) -> None:
    """Someone else's project looks exactly like one that does not exist."""
    project = bench().project(pid)
    if project is None or project["owner"] != user["id"]:
        raise HTTPException(404, "no such project")


router = APIRouter(prefix="/api/bench", dependencies=[Depends(current_user)])
WRITE, MINE = [Depends(guard)], [Depends(guard), Depends(owned)]
READ = [Depends(owned)]


class Brief(BaseModel):
    name: str | None = Field(None, max_length=120)
    objective: str | None = Field(None, max_length=2000)
    constraints: str | None = Field(None, max_length=2000)
    inventory: str | None = Field(None, max_length=4000)
    level: str | None = Field(None, max_length=60)
    built: str | None = Field(None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    notes: str | None = Field(None, max_length=8000)
    tags: str | None = Field(None, max_length=300)
    board: str | None = Field(None, max_length=60)


class ArchiveIn(BaseModel):
    archived: bool


class PartIn(BaseModel):
    type: str = Field(max_length=60)


class ValueIn(BaseModel):
    value: str = Field(max_length=40)


class EndIn(BaseModel):
    part: str
    pin: str


class CheckIn(BaseModel):
    wire: int
    connected: bool


class WireIn(BaseModel):
    a: EndIn
    b: EndIn


class AgentIn(BaseModel):
    question: str = Field("", max_length=2000)


class ApplyIn(BaseModel):
    advice: str
    proposal: int | None = None
    decision: int | None = None
    option: int | None = None


def need(pid: str) -> dict:
    project = bench().project(pid)
    if project is None:
        raise HTTPException(404, "no such project")
    return project


def view(pid: str, n: int | None = None) -> dict:
    project, head = need(pid), bench().revision(pid)
    shown = head if n is None else bench().revision(pid, n)
    if shown is None:
        raise HTTPException(404, "no such revision")
    d = shown["design"]
    computed = analysis.report(d)
    known = {f["message"] for f in design.check(d)}
    return {"project": project, "revision": shown["n"], "head": head["n"], "design": d,
            "findings": design.check(d) + [f for f in computed["findings"] if f["message"] not in known],
            "analysis": {"rows": computed["rows"], "note": computed["note"]}, "steps": analysis.build_steps(d), "questions": design.questions(d), "bom": export.bom(d),
            "history": bench().history(pid), "advice": bench().advice(pid),
            "photos": bench().photo_numbers(pid)}


@router.get("")
def shelf(user: dict = Depends(current_user)) -> dict:
    return {"projects": bench().shelf(user["id"]), "agents": {k: a["label"] for k, a in agents.AGENTS.items()}}


@router.post("", dependencies=WRITE)
def create(brief: Brief, user: dict = Depends(current_user)) -> dict:
    values = brief.model_dump(exclude_none=True)
    values["name"] = values.get("name", "").strip() or "Untitled build"
    return view(bench().create(values, user["id"]))


@router.get("/library")
def library() -> dict:
    """Every board and part the workbench knows, for the mat and the part picker."""
    return {"boards": {k: {"name": b["name"], "left": b["left"], "right": b["right"], "logic": b["logic"]}
                       for k, b in boards.BOARDS.items()},
            "parts": {k: {"name": i.get("name") or k.replace("_", " ").capitalize(), "pins": i["pins"],
                          "category": i.get("category", "basic")}
                      for k, i in design.LIBRARY.items() if k not in boards.BOARDS}}


@router.get("/{pid}", dependencies=READ)
def get(pid: str, revision: int | None = None) -> dict:
    return view(pid, revision)


@router.patch("/{pid}", dependencies=MINE)
def update(pid: str, brief: Brief) -> dict:
    need(pid)
    bench().update(pid, brief.model_dump(exclude_none=True))
    return view(pid)


@router.delete("/{pid}", dependencies=MINE)
def delete(pid: str) -> dict:
    need(pid)
    bench().delete(pid)
    return {"deleted": pid}


MAX_STORED, MAX_READ = 12, 3


def decode(uploads: list[UploadFile]) -> list:
    images = []
    for upload in uploads:
        blob = upload.file.read(20_000_001)
        image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR) if 0 < len(blob) <= 20_000_000 else None
        if image is None or image.shape[0] * image.shape[1] > 50_000_000:
            raise HTTPException(415, f"{upload.filename}: not a supported image under 20 MB")
        scale = 2000 / max(image.shape[:2])  # enough to read pin labels, small enough to store
        images.append(cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image)
    return images


def reconstruct(pid: str, images: list, user: dict) -> None:
    """Send photos to the model and make the result the current design."""
    allow_ai(user)
    try:
        merged, _ = reader.reconstruct(images)
    except Exception as exc:  # no credentials, model error, timeout
        log.exception("photo reading failed")
        raise HTTPException(503, "CircuitSight could not read the photo just now. Try again in a moment.") from exc
    bench().commit(pid, merged, "photo", f"Read from {len(images)} photo{'s' * (len(images) > 1)}")


@router.post("/{pid}/photos", dependencies=MINE)
def add_photos(pid: str, photos: list[UploadFile] = File(...), read: bool = True,
               user: dict = Depends(current_user)) -> dict:
    """read=true replaces the photos and draws the design from them; read=false only keeps them."""
    if len(photos) > (MAX_READ if read else MAX_STORED):
        raise HTTPException(413, f"at most {MAX_READ if read else MAX_STORED} photos")
    images = decode(photos)
    if read:
        reconstruct(pid, images, user)
    with bench().lock:
        kept = [] if read else bench().photo_numbers(pid)
        if len(kept) + len(images) > MAX_STORED:
            raise HTTPException(413, f"a project keeps at most {MAX_STORED} photos")
        if read:
            bench().remove_photo(pid)
        for n, image in enumerate(images, max(kept, default=-1) + 1):
            bench().put_photo(pid, n, cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
    return view(pid)


@router.post("/{pid}/read", dependencies=MINE)
def read_stored(pid: str, user: dict = Depends(current_user)) -> dict:
    """Draw the design from photos already kept with the project."""
    numbers = bench().photo_numbers(pid)[:MAX_READ]
    if not numbers:
        raise HTTPException(422, "add a photo first")
    images = [cv2.imdecode(np.frombuffer(bench().photo(pid, n), np.uint8), cv2.IMREAD_COLOR) for n in numbers]
    reconstruct(pid, images, user)
    return view(pid)


@router.delete("/{pid}/photos/{n}", dependencies=MINE)
def remove_photo(pid: str, n: int) -> dict:
    bench().remove_photo(pid, n)
    return view(pid)


@router.post("/{pid}/archive", dependencies=MINE)
def archive(pid: str, body: ArchiveIn) -> dict:
    bench().archive(pid, body.archived)
    return view(pid)


@router.post("/{pid}/duplicate", dependencies=MINE)
def duplicate(pid: str, user: dict = Depends(current_user)) -> dict:
    """Start a new build on the bench from an old one. Wires go back to "to build"."""
    project = need(pid)
    d = bench().revision(pid)["design"]
    for wire in d["wires"]:
        if wire["status"] != "rejected":
            wire.update(status="proposed", how="copied")
    brief = {k: project.get(k) or "" for k in ("objective", "constraints", "inventory", "level", "tags", "board")}
    copy = bench().create({**brief, "name": f"{project['name']} (copy)"[:120]}, user["id"])
    bench().commit(copy, d, "copy", f"Copied from {project['name']}")
    return view(copy)


def amend(pid: str, edit) -> dict:
    """Confirmations and hand-added wires update the latest revision in place."""
    need(pid)
    with bench().lock:
        head = bench().revision(pid)
        edit(head["design"])
        bench().amend(pid, head["n"], head["design"])
    return view(pid)


@router.post("/{pid}/check", dependencies=MINE)
def check(pid: str, body: CheckIn) -> dict:
    def edit(d):
        if not 0 <= body.wire < len(d["wires"]):
            raise HTTPException(422, "no such connection")
        design.apply_check(d, body.wire, body.connected)

    return amend(pid, edit)


@router.post("/{pid}/wires", dependencies=MINE)
def add_wire(pid: str, body: WireIn) -> dict:
    """A connection you found on the board."""
    def edit(d):
        try:
            changed = ops.apply(d, [{"op": "connect", "a_part": body.a.part, "a_pin": body.a.pin,
                                     "b_part": body.b.part, "b_pin": body.b.pin}])
        except ops.BadOperation as exc:
            raise HTTPException(422, str(exc)) from exc
        live = lambda x: sum(w["status"] != "rejected" for w in x["wires"])
        if live(changed) == live(d):
            raise HTTPException(422, "those pins are already connected")
        changed["wires"][-1].update(status="confirmed", how="added by you")
        d.update(changed)

    return amend(pid, edit)


PREFIX = {"board": "U", "resistor": "R", "led": "D", "diode": "D", "ceramic_capacitor": "C", "electrolytic_capacitor": "C",
          "pushbutton": "S", "battery": "BT"}


@router.post("/{pid}/parts", dependencies=MINE)
def add_part(pid: str, body: PartIn) -> dict:
    """Put a part on the mat by hand."""
    info = design.LIBRARY.get(body.type)
    if info is None:
        raise HTTPException(422, "no such part")

    def edit(d):
        prefix = PREFIX.get("board" if body.type in boards.BOARDS else body.type, "M")
        taken = {p["id"] for p in d["parts"]}
        new = next(f"{prefix}{n}" for n in range(1, 1000) if f"{prefix}{n}" not in taken)
        name = info.get("name") or body.type.replace("_", " ").capitalize()
        d["parts"].append({"id": new, "type": body.type, "name": name, "value": ""})

    return amend(pid, edit)


@router.patch("/{pid}/parts/{part}", dependencies=MINE)
def set_value(pid: str, part: str, body: ValueIn) -> dict:
    return change(pid, {"op": "update_part", "id": part, "name": "", "value": body.value})


@router.delete("/{pid}/parts/{part}", dependencies=MINE)
def remove_part(pid: str, part: str) -> dict:
    return change(pid, {"op": "remove_part", "id": part})


def change(pid: str, op: dict) -> dict:
    with bench().lock:
        head = bench().revision(pid)
        try:
            after = ops.apply(head["design"], [op])
        except ops.BadOperation as exc:
            raise HTTPException(422, str(exc)) from exc
        bench().commit(pid, after, "edit", ops.describe(op))
    return view(pid)


@router.post("/{pid}/agents/{kind}", dependencies=MINE)
def consult(pid: str, kind: str, body: AgentIn, user: dict = Depends(current_user)) -> dict:
    project = need(pid)
    if kind not in agents.AGENTS:
        raise HTTPException(404, "no such agent")
    if not project["objective"].strip():
        raise HTTPException(422, "write down the objective first; the agents design against it")
    if kind == "ask" and not body.question.strip():
        raise HTTPException(422, "ask a question")
    head = bench().revision(pid)
    allow_ai(user)
    try:
        result = agents.run(kind, project, head["design"], body.question.strip())
    except Exception as exc:
        log.exception("agent failed")
        raise HTTPException(503, "CircuitSight could not answer just now. Try again in a moment.") from exc
    for internal in ("_cost_usd", "_seconds"):
        result.pop(internal, None)
    bench().advise(pid, head["n"], kind, body.question.strip(), result)
    return view(pid)


def chosen(pid: str, advice: str, proposal: int | None, decision: int | None, option: int | None) -> tuple[str, list]:
    rows = bench().advice(pid, advice)
    if not rows:
        raise HTTPException(404, "no such advice")
    result = rows[0]["result"]
    try:
        if proposal is not None and proposal >= 0:
            item = result["proposals"][proposal]
            return item["title"], item["operations"]
        item = result["decisions"][decision]["options"][option]
        return f"{result['decisions'][decision]['decision']}: {item['name']}", item["operations"]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(404, "no such proposal") from exc


@router.post("/{pid}/apply", dependencies=MINE)
def apply(pid: str, body: ApplyIn) -> dict:
    need(pid)
    title, operations = chosen(pid, body.advice, body.proposal, body.decision, body.option)
    with bench().lock:
        head = bench().revision(pid)
        try:  # advice may be older than the bench: it is re-checked against what is there now
            changed = ops.apply(head["design"], operations)
        except ops.BadOperation as exc:
            raise HTTPException(409, f"this no longer fits the current design: {exc}") from exc
        bench().commit(pid, changed, "agent", title)
    return view(pid)


@router.post("/{pid}/restore/{n}", dependencies=MINE)
def restore(pid: str, n: int) -> dict:
    need(pid)
    old = bench().revision(pid, n)
    if old is None:
        raise HTTPException(404, "no such revision")
    bench().commit(pid, old["design"], "restore", f"Back to revision {n}")
    return view(pid)


@router.get("/{pid}/preview", dependencies=READ)
def preview(pid: str, advice: str, proposal: int | None = None, decision: int | None = None,
            option: int | None = None) -> dict:
    """What the bench would look like with a proposal applied. Changes nothing."""
    need(pid)
    d = bench().revision(pid)["design"]
    _, operations = chosen(pid, advice, proposal, decision, option)
    try:
        after = ops.apply(d, operations)
    except ops.BadOperation as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"design": after, "changed": sorted(ops.changed_terminals(d, after))}


@router.get("/{pid}/diagram.svg", dependencies=READ)
def draw(pid: str, revision: int | None = None, theme: str = "mat", advice: str | None = None,
         proposal: int | None = None, decision: int | None = None, option: int | None = None,
         wire: int | None = None) -> Response:
    need(pid)
    shown = bench().revision(pid, revision)
    if shown is None:
        raise HTTPException(404, "no such revision")
    d, highlight = shown["design"], None
    if advice:  # preview of a proposal
        _, operations = chosen(pid, advice, proposal, decision, option)
        try:
            after = ops.apply(d, operations)
        except ops.BadOperation as exc:
            raise HTTPException(409, str(exc)) from exc
        d, highlight = after, ops.changed_terminals(d, after)
    if wire is not None and 0 <= wire < len(d["wires"]):  # build mode: light up one connection
        highlight = {design.key(d["wires"][wire][e]) for e in ("a", "b")}
    return Response(diagram.svg(d, theme, highlight), media_type="image/svg+xml")


@router.get("/{pid}/photos/{n}", dependencies=READ)
def photo(pid: str, n: int) -> Response:
    data = bench().photo(pid, n)
    if data is None:
        raise HTTPException(404, "no such photo")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{pid}/export/{fmt}", dependencies=READ)
def download(pid: str, fmt: str) -> PlainTextResponse:
    project, d = need(pid), bench().revision(pid)["design"]
    if fmt == "kicad":
        text, name = export.kicad(d), "bench.net"
    elif fmt == "sheet":
        text, name = export.sheet(project, d), "build-sheet.md"
    elif fmt == "svg":
        text, name = diagram.svg(d, "paper"), "diagram.svg"
    else:
        raise HTTPException(404, "formats: kicad, sheet, svg")
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="{name}"'})
