"""One small database interface: SQLite on your own machine, Postgres when hosted."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT, password TEXT NOT NULL, created DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS events (kind TEXT, who TEXT, at DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT, objective TEXT, constraints TEXT,
    inventory TEXT, level TEXT, created DOUBLE PRECISION, updated DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS revisions (project TEXT, n INTEGER, design TEXT, source TEXT, note TEXT,
    created DOUBLE PRECISION, PRIMARY KEY (project, n));
CREATE TABLE IF NOT EXISTS advice (id TEXT PRIMARY KEY, project TEXT, revision INTEGER, kind TEXT,
    question TEXT, result TEXT, created DOUBLE PRECISION);
CREATE TABLE IF NOT EXISTS photos (project TEXT, n INTEGER, data BLOB, PRIMARY KEY (project, n));
"""
ADDED = {"built": "TEXT DEFAULT ''", "notes": "TEXT DEFAULT ''", "tags": "TEXT DEFAULT ''",
         "board": "TEXT DEFAULT ''", "archived": "DOUBLE PRECISION", "owner": "TEXT"}


class Database:
    def __init__(self, root: Path, url: str | None = None):
        self.lock = threading.RLock()
        self.postgres = bool(url)
        if url:
            import psycopg
            from psycopg.rows import dict_row

            self._connect = lambda: psycopg.connect(url, row_factory=dict_row, prepare_threshold=None)
            self.conn, self.used = self._connect(), time.monotonic()
        else:
            root.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(root / "workbench.db", check_same_thread=False, timeout=15)
            self.conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        tables = TABLES.replace("BLOB", "BYTEA") if self.postgres else TABLES
        with self.transaction():
            for statement in filter(str.strip, tables.split(";")):
                self.run(statement)
            if self.postgres:
                for column, kind in ADDED.items():
                    self.run(f"ALTER TABLE projects ADD COLUMN IF NOT EXISTS {column} {kind}")
            else:
                have = {r["name"] for r in self.all("PRAGMA table_info(projects)")}
                for column, kind in ADDED.items():
                    if column not in have:
                        self.run(f"ALTER TABLE projects ADD COLUMN {column} {kind}")

    @contextmanager
    def transaction(self):
        """Serialised in this process; commits on success. Reconnects a dropped hosted connection."""
        with self.lock:
            if self.postgres:
                self._revive()
            try:
                yield self
                self.conn.commit()
            except BaseException:
                try:
                    self.conn.rollback()
                except Exception:
                    pass
                raise

    def _revive(self) -> None:
        """Hosted databases sleep and drop idle connections, and the client only finds out on use."""
        dead = self.conn.closed or self.conn.broken
        if not dead and time.monotonic() - self.used > 30:
            try:
                self.conn.execute("SELECT 1")
            except Exception:
                dead = True
        if dead:
            self.conn = self._connect()
        self.used = time.monotonic()

    def run(self, sql: str, args: tuple = ()):
        return self.conn.execute(sql.replace("?", "%s") if self.postgres else sql, args)

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.transaction():
            return [dict(r) for r in self.run(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        rows = self.all(sql, args)
        return rows[0] if rows else None

    def write(self, sql: str, args: tuple = ()) -> None:
        with self.transaction():
            self.run(sql, args)


def database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or None
