"""Tests for the map web server: page, health check and WebSocket replay."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi.testclient import TestClient

from airspace_monitor.anomaly.rules import AnomalyEvent
from airspace_monitor.api.server import LiveConfig, create_app
from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.storage import read_session, states_to_frame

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
    return TestClient(create_app(pd.concat(frames, ignore_index=True), speed=0.0))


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
        messages = [websocket.receive_json() for _ in range(5)]

    assert messages[0] == {"type": "hello", "mode": "replay"}
    messages = messages[1:]
    assert [m["type"] for m in messages] == ["snapshot", "snapshot", "snapshot", "end"]
    assert [m["time_s"] for m in messages[:3]] == [100, 110, 120]
    assert [m["aircraft"][0]["lat_deg"] for m in messages[:3]] == [39.0, 40.0, 41.0]


ROW = [
    "4b1805", "THY1234 ", "Turkey", 100, 100, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
]  # fmt: skip


class FakeOpenSky:
    """Answers every poll with a new snapshot of one aircraft; no network, no credits."""

    def __init__(self) -> None:
        self.calls = 0

    def get_states(self, bbox: dict[str, float]) -> dict[str, Any]:
        self.calls += 1
        return {"time": 1000 + 10 * self.calls, "states": [ROW]}


def test_live_mode_sends_new_snapshots_to_the_browser_and_records_them(tmp_path: Path) -> None:
    live = LiveConfig(FakeOpenSky(), tmp_path, duration_s=60, poll_interval_s=0.01)

    with TestClient(create_app(live=live)) as client:
        with client.websocket_connect("/ws") as websocket:
            hello = websocket.receive_json()
            first = websocket.receive_json()
            second = websocket.receive_json()

    assert hello == {"type": "hello", "mode": "live"}
    assert first["type"] == second["type"] == "snapshot"
    assert second["time_s"] > first["time_s"]
    # Leaving the with-block stopped the server, which wrote what it had polled to disk.
    assert len(read_session(tmp_path)) >= 2


def alarm_client(alarm_time_s: int, kind: str = "altitude_loss") -> TestClient:
    """One aircraft at 100, 110 and 120 s, with one alarm dated alarm_time_s."""
    frames = [
        states_to_frame([replace(PLANE, latitude_deg=39.0 + i)], snapshot_time_s=t)
        for i, t in enumerate([100, 110, 120])
    ]
    alarm = AnomalyEvent(PLANE.icao24, kind, alarm_time_s, "")
    app = create_app(pd.concat(frames, ignore_index=True), speed=0.0, alarms=[alarm])
    return TestClient(app)


def test_an_alarm_follows_the_snapshot_at_which_it_is_known() -> None:
    with alarm_client(110).websocket_connect("/ws") as websocket:
        messages = [websocket.receive_json() for _ in range(6)]

    assert [m["type"] for m in messages] == [
        "hello", "snapshot", "snapshot", "alarm", "snapshot", "end",
    ]  # fmt: skip
    assert messages[2]["time_s"] == 110


def test_an_alarm_known_after_the_last_snapshot_is_never_sent() -> None:
    # A silence dated at 110 is known only at 110 + MIN_SILENCE_S, after the recording ends.
    with alarm_client(110, kind="signal_loss").websocket_connect("/ws") as websocket:
        messages = [websocket.receive_json() for _ in range(5)]

    assert "alarm" not in [m["type"] for m in messages]
    assert messages[-1] == {"type": "end"}
