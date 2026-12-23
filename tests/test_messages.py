"""Tests for turning snapshots into map messages."""

import json
from dataclasses import replace

from airspace_monitor.api.messages import snapshot_to_message
from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.storage import states_to_frame

PLANE = parse_state([
    "4b1805", "THY1234 ", "Turkey", 100, 100, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
])  # fmt: skip


def test_message_has_type_time_and_map_fields() -> None:
    rows = states_to_frame([PLANE], snapshot_time_s=105)

    message = snapshot_to_message(105, rows)

    assert message["type"] == "snapshot"
    assert message["time_s"] == 105
    assert message["aircraft"] == [
        {
            "icao24": "4b1805",
            "callsign": "THY1234",
            "lat_deg": 39.93,
            "lon_deg": 32.85,
            "altitude_m": 10668.0,
            "heading_deg": 87.3,
            "velocity_mps": 240.5,
            "on_ground": False,
        }
    ]


def test_aircraft_without_position_is_left_out() -> None:
    no_position = replace(PLANE, icao24="abc123", latitude_deg=None, longitude_deg=None)
    rows = states_to_frame([PLANE, no_position], snapshot_time_s=105)

    message = snapshot_to_message(105, rows)

    assert [a["icao24"] for a in message["aircraft"]] == ["4b1805"]


def test_missing_values_become_json_null() -> None:
    sparse = replace(PLANE, callsign=None, baro_altitude_m=None, true_track_deg=None)
    rows = states_to_frame([sparse], snapshot_time_s=105)

    text = json.dumps(snapshot_to_message(105, rows))

    assert '"callsign": null' in text
    assert '"altitude_m": null' in text
    assert '"heading_deg": null' in text
