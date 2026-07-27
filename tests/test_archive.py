import sqlite3

import cv2
import numpy as np

from circuitsight.server import workbench
from circuitsight.server.app import app
from circuitsight.workspace.store import Workspace

HEADERS = {"X-CircuitSight": "1"}


def test_a_past_build_is_kept_found_and_reused_without_any_model_call(signed_in, monkeypatch):
    monkeypatch.setattr(workbench.reader, "reconstruct", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sent")))
    client = signed_in(app)
    pid = client.post("/api/bench", json={"name": "Old clock", "tags": "clock, desk", "built": "2025-03-01"},
                      headers=HEADERS).json()["project"]["id"]
    client.post(f"/api/bench/{pid}/archive", json={"archived": True}, headers=HEADERS)
    png = cv2.imencode(".png", np.zeros((20, 20, 3), np.uint8))[1].tobytes()
    for _ in range(2):  # stored photos accumulate
        view = client.post(f"/api/bench/{pid}/photos?read=false", files={"photos": ("a.png", png)}, headers=HEADERS)
    assert view.json()["photos"] == [0, 1]
    entry = client.get("/api/bench").json()["projects"][0]
    assert entry["archived"] and entry["tags"] == "clock, desk" and entry["photos"] == [0, 1]
    assert client.delete(f"/api/bench/{pid}/photos/0", headers=HEADERS).json()["photos"] == [1]
    copy = client.post(f"/api/bench/{pid}/duplicate", headers=HEADERS).json()["project"]
    assert copy["name"] == "Old clock (copy)" and copy["archived"] is None


def test_an_older_database_gains_the_archive_columns(tmp_path):
    db = sqlite3.connect(tmp_path / "workbench.db")
    db.executescript("""CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT, objective TEXT, constraints TEXT,
        inventory TEXT, level TEXT, created REAL, updated REAL);
        INSERT INTO projects VALUES ('a','Kept','','','','',1,1);""")
    db.commit()
    db.close()
    store = Workspace(tmp_path)
    assert store.project("a")["name"] == "Kept" and store.project("a")["archived"] is None
    assert store.create({"name": "New"})
