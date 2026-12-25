"""Tests for the per-report features the Isolation Forest learns from."""

import pandas as pd
import pytest

from airspace_monitor.anomaly.features import FEATURE_COLUMNS, window_features


def flight(
    altitudes_m: list[float | None],
    headings_deg: list[float],
    times_s: list[int] | None = None,
    on_ground: list[bool] | None = None,
) -> pd.DataFrame:
    """One aircraft; one report every 10 s unless times are given."""
    n = len(altitudes_m)
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * n,
            "snapshot_time_s": times_s or [10 * (i + 1) for i in range(n)],
            "on_ground": on_ground or [False] * n,
            "baro_altitude_m": pd.array(altitudes_m, dtype="Float64"),
            "true_track_deg": pd.array(headings_deg, dtype="Float64"),
        }
    )


def test_level_straight_flight_has_no_loss_no_turn_and_the_normal_report_gap() -> None:
    features = window_features(flight([10_000] * 5, [90] * 5))
    assert list(features["altitude_loss_m"]) == [0] * 5
    assert list(features["turn_deg"]) == [0] * 5
    assert list(features["silence_s"]) == [0, 10, 10, 10, 10]


def test_altitude_loss_is_measured_from_the_highest_point_in_the_window() -> None:
    features = window_features(flight([10_000, 10_200, 9_900, 9_000], [90] * 4))
    assert list(features["altitude_loss_m"]) == [0, 0, 300, 1_200]


def test_altitude_lost_more_than_the_window_ago_is_forgotten() -> None:
    # 400 s apart: the 300 s window ending at the second report holds only that report.
    features = window_features(flight([10_000, 5_000], [90, 90], times_s=[10, 410]))
    assert list(features["altitude_loss_m"]) == [0, 0]


def test_turn_crosses_north_the_short_way_and_ignores_its_direction() -> None:
    right = window_features(flight([10_000] * 3, [350, 10, 30]))
    left = window_features(flight([10_000] * 3, [30, 10, 350]))
    assert list(right["turn_deg"]) == pytest.approx([0, 20, 40])
    assert list(left["turn_deg"]) == pytest.approx([0, 20, 40])


def test_a_report_without_altitude_still_proves_contact_but_is_not_a_feature_row() -> None:
    features = window_features(flight([10_000, None, 10_000], [90] * 3))
    assert list(features["snapshot_time_s"]) == [10, 30]
    # The middle report was a contact: the silence before the last one is 10 s, not 20 s.
    assert list(features["silence_s"]) == [0, 10]


def test_ground_reports_are_left_out() -> None:
    history = flight([0, 300, 600], [90] * 3, on_ground=[True, False, False])
    assert list(window_features(history)["snapshot_time_s"]) == [20, 30]


def test_an_aircraft_never_airborne_gives_an_empty_frame_with_numeric_columns() -> None:
    features = window_features(flight([0, 0], [90, 90], on_ground=[True, True]))
    assert features.empty
    assert all(pd.api.types.is_numeric_dtype(features[c]) for c in FEATURE_COLUMNS)
