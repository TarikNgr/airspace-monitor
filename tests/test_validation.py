"""Tests for parsing OpenSky rows and filtering unusable state vectors."""

from dataclasses import replace

from airspace_monitor.ingest.models import StateVector, parse_state
from airspace_monitor.ingest.validation import reject_reason, split_valid

NOW_S = 1_700_000_100
RAW_ROW = [
    "4b1805", "THY1234 ", "Turkey", NOW_S, NOW_S, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
]  # fmt: skip
GOOD_STATE = parse_state(RAW_ROW)


def test_parse_state_maps_fields() -> None:
    state = parse_state(RAW_ROW)

    assert state.icao24 == "4b1805"
    assert state.longitude_deg == 32.85
    assert state.latitude_deg == 39.93
    assert state.baro_altitude_m == 10668.0
    assert state.geo_altitude_m == 10900.0
    assert state.velocity_mps == 240.5
    assert state.squawk == "1234"


def test_parse_state_strips_callsign() -> None:
    assert parse_state(RAW_ROW).callsign == "THY1234"


def test_parse_state_blank_callsign_is_none() -> None:
    row = list(RAW_ROW)
    row[1] = "        "

    assert parse_state(row).callsign is None


def test_good_state_is_kept() -> None:
    assert reject_reason(GOOD_STATE, NOW_S) is None


def test_missing_position_is_rejected() -> None:
    state = replace(GOOD_STATE, latitude_deg=None)

    assert reject_reason(state, NOW_S) == "no_position"


def test_on_ground_is_rejected() -> None:
    state = replace(GOOD_STATE, on_ground=True)

    assert reject_reason(state, NOW_S) == "on_ground"


def test_position_exactly_at_age_limit_is_kept() -> None:
    state = replace(GOOD_STATE, time_position_s=NOW_S - 15)

    assert reject_reason(state, NOW_S, max_position_age_s=15) is None


def test_position_just_over_age_limit_is_rejected() -> None:
    state = replace(GOOD_STATE, time_position_s=NOW_S - 16)

    assert reject_reason(state, NOW_S, max_position_age_s=15) == "stale_position"


def test_missing_position_time_is_rejected() -> None:
    state = replace(GOOD_STATE, time_position_s=None)

    assert reject_reason(state, NOW_S) == "stale_position"


def test_split_valid_counts_reasons() -> None:
    states: list[StateVector] = [
        GOOD_STATE,
        replace(GOOD_STATE, on_ground=True),
        replace(GOOD_STATE, on_ground=True),
        replace(GOOD_STATE, longitude_deg=None),
    ]

    valid, rejected = split_valid(states, NOW_S)

    assert valid == [GOOD_STATE]
    assert rejected == {"on_ground": 2, "no_position": 1}
