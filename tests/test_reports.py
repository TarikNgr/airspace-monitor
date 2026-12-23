"""Tests for turning an OpenSky snapshot into tracker reports."""

import pytest

from airspace_monitor.geo.enu import GeoPoint
from airspace_monitor.ingest.models import StateVector, parse_state
from airspace_monitor.ingest.storage import states_to_frame
from airspace_monitor.tracking.reports import snapshot_reports

ORIGIN = GeoPoint(39.0, 35.5)
SNAPSHOT_S = 110


def aircraft(
    icao24: str,
    time_position_s: int | None,
    on_ground: bool = False,
    velocity_mps: float | None = 200.0,
    true_track_deg: float | None = 90.0,
) -> StateVector:
    """An aircraft right above the origin, reported at `time_position_s`."""
    has_position = time_position_s is not None
    return parse_state([
        icao24, "TEST", "Turkey", time_position_s, 108,
        35.5 if has_position else None, 39.0 if has_position else None, 10000.0, on_ground,
        velocity_mps, true_track_deg, 0.0, None, 10000.0, "1000", False, 0,
    ])  # fmt: skip


def reports_of(*states: StateVector) -> dict[str, tuple[float, float]]:
    rows = states_to_frame(list(states), snapshot_time_s=SNAPSHOT_S)
    return {r.icao24: (r.east_m, r.north_m) for r in snapshot_reports(rows, SNAPSHOT_S, ORIGIN)}


def test_position_is_pushed_forward_along_its_own_velocity_by_its_age() -> None:
    # 10 s old, 200 m/s on heading 90 (east): 2 km east of where it was reported.
    east_m, north_m = reports_of(aircraft("abc", time_position_s=100))["abc"]

    assert east_m == pytest.approx(2000.0)
    assert north_m == pytest.approx(0.0, abs=1e-6)


def test_heading_zero_is_north() -> None:
    east_m, north_m = reports_of(aircraft("abc", 100, true_track_deg=0.0))["abc"]

    assert (east_m, north_m) == pytest.approx((0.0, 2000.0), abs=1e-6)


def test_unknown_velocity_leaves_the_position_where_it_was() -> None:
    assert reports_of(aircraft("abc", 105, velocity_mps=None))["abc"] == (0.0, 0.0)


def test_ground_stale_and_positionless_aircraft_are_left_out() -> None:
    result = reports_of(
        aircraft("ok", 100),
        aircraft("ground", 100, on_ground=True),
        aircraft("stale", 80),  # 30 s old
        aircraft("nopos", None),
    )

    assert list(result) == ["ok"]
