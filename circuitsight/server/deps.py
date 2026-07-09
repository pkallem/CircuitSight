"""Shared server objects."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from ..workspace.db import database_url
from ..workspace.store import Workspace

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def bench() -> Workspace:
    if os.environ.get("VERCEL") and not database_url():
        raise RuntimeError("Set DATABASE_URL: a hosted function cannot keep accounts or projects on its own disk")
    data = os.environ.get("CIRCUITSIGHT_DATA") or ROOT / "data" / "app"
    return Workspace(Path(data) / "bench")
