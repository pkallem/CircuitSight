"""SQLite project storage: one JSON document per project, photos on disk."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path


class Store:
    def __init__(self, root: Path):
        self.photos = root / "photos"
        self.photos.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(root / "circuitsight.db", check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS projects "
                        "(id TEXT PRIMARY KEY, name TEXT, created REAL, data TEXT)")
        self.db.commit()

    def create(self, name: str, data: dict) -> str:
        pid = uuid.uuid4().hex
        with self.lock, self.db:
            self.db.execute("INSERT INTO projects VALUES (?,?,?,?)", (pid, name, time.time(), json.dumps(data)))
        return pid

    def load(self, pid: str) -> dict | None:
        with self.lock:
            row = self.db.execute("SELECT data FROM projects WHERE id=?", (pid,)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, pid: str, data: dict) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE projects SET data=? WHERE id=?", (json.dumps(data), pid))

    def list(self) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT id, name, created FROM projects ORDER BY created DESC").fetchall()
        return [{"id": i, "name": n, "created": c} for i, n, c in rows]

    def delete(self, pid: str) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM projects WHERE id=?", (pid,))
        for path in self.photos.glob(f"{pid}_*"):
            path.unlink()
