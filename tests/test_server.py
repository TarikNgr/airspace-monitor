"""Tests for the map web server: page, health check and WebSocket replay."""

from dataclasses import replace

import pandas as pd
from fastapi.testclient import TestClient

from airspace_monitor.api.server import app
from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.storage import states_to_frame

PLANE = parse_state([
    "4b1805", "THY1234 ", "Turkey", 100, 100, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
])  # fmt: skip


def make_client(snapshot_times_s: list[int]) -> TestClient:
    """A test client whose server replays one aircraft at the given times, with no waiting."""
    frames = [
        states_to_frame([replace(PLANE, latitude_deg=39.0 + i)], snapshot_time_s=t)
        for i, t in enumerate(snapshot_times_s)
    ]
    app.state.frame = pd.concat(frames, ignore_index=True)
    app.state.speed = 0.0
    return TestClient(app)


def test_health_says_ok() -> None:
    response = make_client([100]).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_serves_the_map_page() -> None:
    response = make_client([100]).get("/")

    assert response.status_code == 200
    assert "leaflet" in response.text


def test_websocket_sends_snapshots_in_order_then_end() -> None:
    client = make_client([100, 110, 120])

    with client.websocket_connect("/ws") as websocket:
        messages = [websocket.receive_json() for _ in range(4)]

    assert [m["type"] for m in messages] == ["snapshot", "snapshot", "snapshot", "end"]
    assert [m["time_s"] for m in messages[:3]] == [100, 110, 120]
    assert [m["aircraft"][0]["lat_deg"] for m in messages[:3]] == [39.0, 40.0, 41.0]
