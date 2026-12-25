"""Tests for injecting known anomalies into a recorded flight."""

import pandas as pd

from airspace_monitor.anomaly.inject import inject_dive, inject_silence, inject_squawk
from airspace_monitor.anomaly.metrics import score_events
from airspace_monitor.anomaly.rules import altitude_loss_events, emergency_squawk_events


def recorded(reports: int = 30) -> pd.DataFrame:
    """One aircraft, one report every 10 s from t = 10, squawking 1000."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * reports,
            "snapshot_time_s": [10 * (i + 1) for i in range(reports)],
            "squawk": pd.array(["1000"] * reports, dtype="string"),
        }
    )


def test_silence_deletes_exactly_the_reports_in_the_window() -> None:
    changed, truth = inject_silence(recorded(), start_s=100, duration_s=60)
    # 100, 110, ..., 150 are gone; 160 is the first report after the window.
    assert list(changed["snapshot_time_s"]) == [t for t in range(10, 310, 10) if not 100 <= t < 160]
    assert (truth.icao24, truth.kind, truth.time_s) == ("4b1805", "signal_loss", 100)


def test_squawk_changes_the_code_from_the_start_on() -> None:
    changed, truth = inject_squawk(recorded(), start_s=100, squawk="7600")
    assert set(changed.loc[changed["snapshot_time_s"] < 100, "squawk"]) == {"1000"}
    assert set(changed.loc[changed["snapshot_time_s"] >= 100, "squawk"]) == {"7600"}
    assert (truth.kind, truth.time_s, truth.detail) == ("radio_failure", 100, "7600")


def test_injecting_never_changes_the_recording_it_was_given() -> None:
    # The same flight is reused for several injections: each must start from the original.
    original = recorded()
    untouched = original.copy()
    inject_squawk(original, start_s=100)
    inject_silence(original, start_s=100, duration_s=60)
    pd.testing.assert_frame_equal(original, untouched)


def test_the_squawk_rule_finds_the_injected_emergency() -> None:
    changed, truth = inject_squawk(recorded(), start_s=100)
    score = score_events([truth], emergency_squawk_events(changed))
    assert (score.true_positives, score.false_positives, score.false_negatives) == (1, 0, 0)


def cruising(reports: int = 60) -> pd.DataFrame:
    """One aircraft in level flight at 10 000 m, one report every 10 s from t = 10."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * reports,
            "snapshot_time_s": [10 * (i + 1) for i in range(reports)],
            "baro_altitude_m": [10_000.0] * reports,
            "vertical_rate_mps": [0.0] * reports,
        }
    )


def altitude_at(flight: pd.DataFrame, time_s: int) -> float:
    return flight.loc[flight["snapshot_time_s"] == time_s, "baro_altitude_m"].item()


def test_dive_descends_at_the_rate_during_the_window() -> None:
    changed, truth = inject_dive(cruising(), start_s=100, rate_mps=30, duration_s=120)
    assert altitude_at(changed, 90) == 10_000
    assert altitude_at(changed, 150) == 10_000 - 30 * 50
    in_dive = changed["snapshot_time_s"].between(100, 210)
    assert set(changed.loc[in_dive, "vertical_rate_mps"]) == {-30}
    assert (truth.kind, truth.time_s) == ("altitude_loss", 100)


def test_after_the_dive_the_aircraft_stays_lower_and_flies_level() -> None:
    # Without the upper clip it would keep sinking 30 m/s, far below the ground.
    changed, _ = inject_dive(cruising(), start_s=100, rate_mps=30, duration_s=120)
    assert altitude_at(changed, 220) == 10_000 - 3_600
    assert altitude_at(changed, 600) == 10_000 - 3_600
    assert set(changed.loc[changed["snapshot_time_s"] >= 220, "vertical_rate_mps"]) == {0}


def test_dive_leaves_the_given_recording_unchanged() -> None:
    original = cruising()
    untouched = original.copy()
    inject_dive(original, start_s=100, rate_mps=30, duration_s=120)
    pd.testing.assert_frame_equal(original, untouched)


def test_the_altitude_rule_finds_an_emergency_dive_but_not_a_slow_one() -> None:
    fast, truth = inject_dive(cruising(), start_s=100, rate_mps=30, duration_s=120)
    assert score_events([truth], altitude_loss_events(fast)).true_positives == 1
    slow, truth = inject_dive(cruising(), start_s=100, rate_mps=20, duration_s=120)
    assert score_events([truth], altitude_loss_events(slow)).false_negatives == 1
