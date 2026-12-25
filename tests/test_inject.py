"""Tests for injecting known anomalies into a recorded flight."""

import pandas as pd

from airspace_monitor.anomaly.inject import inject_silence, inject_squawk
from airspace_monitor.anomaly.metrics import score_events
from airspace_monitor.anomaly.rules import emergency_squawk_events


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
