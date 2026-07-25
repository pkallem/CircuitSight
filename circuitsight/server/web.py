"""The hosted app: accounts and the workbench. No local-only research routes, no heavy models."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from . import auth, workbench
from .deps import ROOT

app = FastAPI(title="CircuitSight", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.include_router(workbench.router)


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


if (ROOT / "frontend" / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True), name="ui")
