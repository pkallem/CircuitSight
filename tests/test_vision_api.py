import numpy as np
import pytest

from circuitsight.bench.dataset import make_case
from circuitsight.vision.infer import MODELS, fuse, hole_distribution
from circuitsight.vision.rectify import BoardNotFound, rectify

trained = pytest.mark.skipif(not (MODELS / "detector.pt").exists(), reason="no trained weights")


def test_benchmark_is_reproducible():
    a, b = make_case("standard", 5, views=1), make_case("standard", 5, views=1)
    assert a[2] == b[2] and np.array_equal(a[1][0], b[1][0])


def test_rectification_recovers_known_points():
    import cv2
    for index in range(5):
        circuit, photos, record = make_case("standard", index, views=1)
        _, matrix = rectify(photos[0])
        from circuitsight.board import Board
        points = np.array([[record["views"][0]["holes"][f"{c.id}:{t}"]] for c in circuit.components for t in (0, 1)], np.float32)
        warped = cv2.perspectiveTransform(points, matrix)[:, 0]
        expected = [Board().xy(h) for c in circuit.components for h in c.pins]
        error = np.linalg.norm(warped - [(x * 16, (y + 1.5) * 16) for x, y in expected], axis=1)
        assert error.max() < 4  # a quarter of the hole pitch


def test_no_board_is_an_error():
    with pytest.raises(BoardNotFound):
        rectify(np.zeros((400, 600, 3), np.uint8))


def test_hole_distribution_peaks_on_nearest_hole():
    d = hole_distribution((10.1, 3.05), 0.35)
    assert max(d, key=d.get) == "a10" and sum(d.values()) == pytest.approx(1, abs=0.01)


def test_fusing_agreeing_views_sharpens_belief():
    part = {"kind": "resistor", "ends": [np.array([168.0, 72.0]), np.array([250.0, 72.0])],
            "score": 0.9, "values": {330.0: 0.6, 3300.0: 0.4}, "flip": 0.0, "attrs": {}}
    one = fuse([([part], [])]).parts[0]
    two = fuse([([part], []), ([part], [])]).parts[0]
    assert max(two.holes[0].values()) > max(one.holes[0].values())


@trained
def test_api_round_trip(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("CIRCUITSIGHT_DATA", str(tmp_path))
    from circuitsight.server import app as server
    server.store.cache_clear()
    client = TestClient(server.app)
    project = client.post("/api/demo?index=1&split=standard").json()
    pid = project["id"]
    assert project["circuit"]["components"] and client.get(f"/api/projects/{pid}/photos/0").status_code == 200
    if project["suggestion"]:
        reading = client.get(f"/api/projects/{pid}/simulated-reading").json()
        probe = {k: project["suggestion"][k] for k in ("mode", "a", "b")}
        updated = client.post(f"/api/projects/{pid}/measurements", json={"probe": probe, **reading}).json()
        assert updated["summary"]["measurements"] == 1
        assert client.delete(f"/api/projects/{pid}/measurements/last").json()["summary"]["measurements"] == 0
    for fmt in ("spice", "kicad", "json"):
        assert client.get(f"/api/projects/{pid}/export/{fmt}").status_code == 200
    bad = {"components": [{"id": "R1", "kind": "resistor", "pins": ["z1", "a2"]}]}
    assert client.put(f"/api/projects/{pid}/circuit", json=bad).status_code == 422
    assert client.get("/api/projects/nope").status_code == 404
    junk = {"photos": ("x.jpg", b"not an image", "image/jpeg")}
    assert client.post("/api/projects", files=junk).status_code == 415
