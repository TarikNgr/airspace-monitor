"""Tests for the rule-based anomaly detectors."""

import pandas as pd

from airspace_monitor.anomaly.rules import emergency_squawk_events


def history(squawks: list[str | None]) -> pd.DataFrame:
    """One aircraft, one report every 10 s, with the given transponder codes."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * len(squawks),
            "snapshot_time_s": [10 * (i + 1) for i in range(len(squawks))],
            "squawk": pd.array(squawks, dtype="string"),
        }
    )


def events_of(squawks: list[str | None]) -> list[tuple[int, str, str]]:
    return [(e.time_s, e.kind, e.detail) for e in emergency_squawk_events(history(squawks))]


def test_normal_codes_raise_nothing() -> None:
    assert events_of(["1000", "1000", "2345", None]) == []


def test_a_long_emergency_is_one_event_not_one_per_report() -> None:
    assert events_of(["1000", "7700", "7700", "7700", "7700"]) == [
        (20, "general_emergency", "7700")
    ]


def test_a_missing_code_does_not_restart_the_emergency() -> None:
    # The code dropped out for one report; the aircraft never left 7700.
    assert events_of(["7700", None, "7700"]) == [(10, "general_emergency", "7700")]


def test_leaving_and_re_entering_an_emergency_is_two_events() -> None:
    assert [t for t, _, _ in events_of(["7700", "1000", "7700"])] == [10, 30]


def test_each_emergency_code_has_its_own_meaning() -> None:
    assert [kind for _, kind, _ in events_of(["7500", "7600", "7700"])] == [
        "hijack",
        "radio_failure",
        "general_emergency",
    ]
