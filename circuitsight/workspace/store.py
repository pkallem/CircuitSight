"""Projects, design revisions, photos and agent advice."""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from .db import Database, database_url
from .ops import empty

BRIEF = ("name", "objective", "constraints", "inventory", "level", "built", "notes", "tags", "board")


class Workspace:
    def __init__(self, root: Path, url: str | None = None):
        self.db = Database(root, url or database_url())
        self.lock = self.db.lock
        if not self.db.postgres:
            self._import_photo_files(root / "photos")

    def _import_photo_files(self, folder: Path) -> None:
        """Photos used to be files; copy any into the database (the files are left in place)."""
        marker = folder / ".imported"
        if not folder.is_dir() or marker.exists():
            return
        for path in folder.glob("*_*.jpg"):
            pid, number = path.stem.rsplit("_", 1)
            if number.isdigit() and self.project(pid) and self.photo(pid, int(number)) is None:
                self.put_photo(pid, int(number), path.read_bytes())
        marker.touch()

    def create(self, brief: dict, owner: str | None = None) -> str:
        pid, now = uuid.uuid4().hex, time.time()
        self.db.write(f"INSERT INTO projects (id, {', '.join(BRIEF)}, owner, created, updated) "
                      f"VALUES ({','.join('?' * (len(BRIEF) + 4))})",
                      (pid, *(brief.get(k, "") for k in BRIEF), owner, now, now))
        self.commit(pid, empty(), "start", "Empty bench")
        return pid

    def claim_unowned(self, owner: str) -> None:
        self.db.write("UPDATE projects SET owner=? WHERE owner IS NULL", (owner,))

    def project(self, pid: str) -> dict | None:
        return self.db.one("SELECT * FROM projects WHERE id=?", (pid,))

    def shelf(self, owner: str) -> list[dict]:
        """One person's projects, with what each design is made of (so the archive can be searched)."""
        rows = self.db.all(
            "SELECT p.id, p.name, p.objective, p.built, p.notes, p.tags, p.board, p.archived, p.created, p.updated, "
            "r.n AS revisions, r.design FROM projects p JOIN revisions r ON r.project = p.id AND r.n = "
            "(SELECT MAX(n) FROM revisions WHERE project = p.id) WHERE p.owner=? ORDER BY p.updated DESC", (owner,))
        numbers: dict[str, list[int]] = {}
        for row in self.db.all("SELECT ph.project, ph.n FROM photos ph JOIN projects p ON p.id = ph.project "
                               "WHERE p.owner=? ORDER BY ph.n", (owner,)):
            numbers.setdefault(row["project"], []).append(row["n"])
        for item in rows:
            parts = json.loads(item.pop("design"))["parts"]
            item["parts"] = [{"type": p["type"], "name": p.get("name", "")} for p in parts]
            item["photos"] = numbers.get(item["id"], [])
        return rows

    def archive(self, pid: str, archived: bool) -> None:
        self.db.write("UPDATE projects SET archived=?, updated=? WHERE id=?",
                      (time.time() if archived else None, time.time(), pid))

    def update(self, pid: str, brief: dict) -> None:
        fields = [k for k in BRIEF if k in brief]
        if fields:
            self.db.write(f"UPDATE projects SET {', '.join(f'{k}=?' for k in fields)}, updated=? WHERE id=?",
                          (*(brief[k] for k in fields), time.time(), pid))

    def delete(self, pid: str) -> None:
        with self.db.transaction():
            for table, column in (("projects", "id"), ("revisions", "project"), ("advice", "project"), ("photos", "project")):
                self.db.run(f"DELETE FROM {table} WHERE {column}=?", (pid,))

    # -- photos -------------------------------------------------------------
    def photo_numbers(self, pid: str) -> list[int]:
        return [r["n"] for r in self.db.all("SELECT n FROM photos WHERE project=? ORDER BY n", (pid,))]

    def photo(self, pid: str, n: int) -> bytes | None:
        row = self.db.one("SELECT data FROM photos WHERE project=? AND n=?", (pid, n))
        return bytes(row["data"]) if row else None

    def put_photo(self, pid: str, n: int, data: bytes) -> None:
        self.db.write("INSERT INTO photos (project, n, data) VALUES (?,?,?)", (pid, n, data))

    def remove_photo(self, pid: str, n: int | None = None) -> None:
        self.db.write("DELETE FROM photos WHERE project=? AND (CAST(? AS INTEGER) IS NULL OR n=?)", (pid, n, n))

    # -- revisions ----------------------------------------------------------
    def commit(self, pid: str, design: dict, source: str, note: str) -> int:
        with self.db.transaction():
            n = self.db.run("SELECT COALESCE(MAX(n), 0) + 1 AS n FROM revisions WHERE project=?", (pid,)).fetchone()["n"]
            self.db.run("INSERT INTO revisions VALUES (?,?,?,?,?,?)",
                        (pid, n, json.dumps(design), source, note[:200], time.time()))
            self.db.run("UPDATE projects SET updated=? WHERE id=?", (time.time(), pid))
        return n

    def amend(self, pid: str, n: int, design: dict) -> None:
        with self.db.transaction():
            self.db.run("UPDATE revisions SET design=? WHERE project=? AND n=?", (json.dumps(design), pid, n))
            self.db.run("UPDATE projects SET updated=? WHERE id=?", (time.time(), pid))

    def revision(self, pid: str, n: int | None = None) -> dict | None:
        sql = "SELECT * FROM revisions WHERE project=?" + (" AND n=?" if n is not None else "") + " ORDER BY n DESC LIMIT 1"
        row = self.db.one(sql, (pid,) if n is None else (pid, n))
        return {**row, "design": json.loads(row["design"])} if row else None

    def history(self, pid: str) -> list[dict]:
        return self.db.all("SELECT n, source, note, created FROM revisions WHERE project=? ORDER BY n DESC", (pid,))

    # -- advice -------------------------------------------------------------
    def advise(self, pid: str, revision: int, kind: str, question: str, result: dict) -> str:
        aid = uuid.uuid4().hex
        self.db.write("INSERT INTO advice VALUES (?,?,?,?,?,?,?)",
                      (aid, pid, revision, kind, question, json.dumps(result), time.time()))
        return aid

    def advice(self, pid: str, aid: str | None = None) -> list[dict]:
        sql = "SELECT * FROM advice WHERE project=?" + (" AND id=?" if aid else "") + " ORDER BY created DESC LIMIT 40"
        rows = self.db.all(sql, (pid, aid) if aid else (pid,))
        return [{**r, "result": json.loads(r["result"])} for r in rows]
