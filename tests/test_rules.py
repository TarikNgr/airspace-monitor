"""Tests for the rule-based anomaly detectors."""

import pandas as pd
import pytest

from airspace_monitor.anomaly.coverage import cell_of, learn_blind_cells
from airspace_monitor.anomaly.rules import (
    AnomalyEvent,
    altitude_loss_events,
    circling_events,
    edge_distance_km,
    emergency_squawk_events,
    heading_change_deg,
    signal_loss_events,
)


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


def flight(altitudes_m: list[float], rates_mps: list[float]) -> pd.DataFrame:
    """One aircraft, one report every 10 s, with the given altitudes and vertical rates."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * len(altitudes_m),
            "snapshot_time_s": [10 * (i + 1) for i in range(len(altitudes_m))],
            "baro_altitude_m": altitudes_m,
            "vertical_rate_mps": rates_mps,
        }
    )


def dive(start_m: float, rate_mps: float, reports: int) -> pd.DataFrame:
    """A steady descent at rate_mps, reported every 10 s."""
    altitudes = [start_m - rate_mps * 10 * i for i in range(reports)]
    return flight(altitudes, [-rate_mps] * reports)


def test_a_normal_descent_raises_nothing() -> None:
    # 10 m/s is a normal airliner descent: 600 m per minute, well below the loss threshold.
    assert altitude_loss_events(dive(10_000, 10, 20)) == []


def test_an_emergency_descent_is_detected_once_the_window_has_lost_enough() -> None:
    # 30 m/s loses 300 m per report: the window first holds 1500 m of loss at the 6th report.
    events = altitude_loss_events(dive(10_000, 30, 8))
    assert [(e.time_s, e.kind) for e in events] == [(60, "altitude_loss")]
    assert events[0].detail == "lost 1500 m in 60 s"


def test_a_long_dive_is_one_event_not_one_per_report() -> None:
    assert len(altitude_loss_events(dive(10_000, 30, 30))) == 1


def test_an_altitude_glitch_with_a_normal_vertical_rate_raises_nothing() -> None:
    # Real case from the recording: one report drops 1900 m and comes back.
    history = flight([2453, 571, 2164], [-6.5, -6.5, -6.5])
    assert altitude_loss_events(history) == []


def test_a_fast_vertical_rate_without_altitude_loss_raises_nothing() -> None:
    # The vertical rate alone says "diving", but the altitude stays level.
    history = flight([10_000] * 8, [0, 0, 0, -30, 0, 0, 0, 0])
    assert altitude_loss_events(history) == []


def test_a_slow_loss_spread_over_more_than_the_window_raises_nothing() -> None:
    # 20 m/s loses 1200 m per minute: 1500 m in total, but never within 60 s.
    assert altitude_loss_events(dive(10_000, 20, 20)) == []


def test_reports_missing_altitude_or_rate_are_ignored() -> None:
    # A missing rate in the middle of the dive is "unknown", not "the dive ended":
    # it must not split one dive into two alarms.
    history = dive(10_000, 30, 12)
    history.loc[2, "baro_altitude_m"] = None
    history.loc[7, "vertical_rate_mps"] = None
    assert len(altitude_loss_events(history)) == 1


def contacts(
    times_s: list[int], altitudes_m: list[float | None], latitude_deg: float = 39.0
) -> pd.DataFrame:
    """One airborne aircraft seen at the given times, in the middle of Turkey by default."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * len(times_s),
            "snapshot_time_s": times_s,
            "on_ground": [False] * len(times_s),
            "baro_altitude_m": pd.array(altitudes_m, dtype="Float64"),
            "latitude_deg": [latitude_deg] * len(times_s),
            "longitude_deg": [35.5] * len(times_s),
        }
    )


def silences(history: pd.DataFrame, end_time_s: int | None = None) -> list[AnomalyEvent]:
    """Signal loss events; by default the recording ends at the last contact."""
    if end_time_s is None:
        end_time_s = int(history["snapshot_time_s"].max())
    return signal_loss_events(history, end_time_s)


def test_edge_distance_is_measured_to_the_nearest_edge() -> None:
    # 0.5 deg north of the southern edge (36 N); every other edge is much further away.
    assert edge_distance_km(36.5, 35.5) == pytest.approx(55.5)


def test_a_short_dropout_raises_nothing() -> None:
    assert silences(contacts([10, 20, 110], [10_000, 10_000, 10_000])) == []


def test_a_long_silence_at_cruise_altitude_is_one_event_at_the_last_contact() -> None:
    events = silences(contacts([10, 20, 320, 330], [10_000] * 4))
    assert [(e.time_s, e.kind, e.detail) for e in events] == [
        (20, "signal_loss", "silent for 300 s at 10000 m")
    ]


def test_a_silence_at_low_altitude_raises_nothing() -> None:
    # Near an airport the aircraft drops under the receivers' horizon.
    assert silences(contacts([10, 310], [2_000, 2_000])) == []


def test_a_silence_near_the_box_edge_raises_nothing() -> None:
    # 41.8 N is 22 km from the northern edge: the aircraft may have left the box and come back.
    assert silences(contacts([10, 310], [10_000, 10_000], latitude_deg=41.8)) == []


def test_a_silence_after_a_report_without_altitude_raises_nothing() -> None:
    # Unknown altitude: we cannot say it was high enough to be seen, and it must not crash.
    assert silences(contacts([10, 310], [None, 10_000])) == []


def test_a_report_without_altitude_still_proves_the_transponder_was_on() -> None:
    # Gaps of 90 s each; dropping the middle report would invent a 180 s silence.
    assert silences(contacts([10, 100, 190], [10_000, None, 10_000])) == []


def test_an_aircraft_that_never_comes_back_is_silent_until_the_recording_ends() -> None:
    # Real transponder switch-offs (e.g. MH370) never reappear: the end of the recording
    # closes the silence.
    events = silences(contacts([10, 20], [10_000, 10_000]), end_time_s=320)
    assert [(e.time_s, e.detail) for e in events] == [(20, "silent for 300 s at 10000 m")]


def test_a_recording_that_ends_soon_after_the_last_contact_raises_nothing() -> None:
    assert silences(contacts([10, 20], [10_000, 10_000]), end_time_s=120) == []


def test_cells_split_at_multiples_of_the_cell_size_even_below_zero() -> None:
    assert cell_of(39.2, 35.7) == cell_of(39.4, 35.9)
    assert cell_of(39.6, 35.7) != cell_of(39.4, 35.7)
    # int() would put -0.2 and +0.2 in the same cell, making it twice as wide.
    assert cell_of(-0.2, 10.0) != cell_of(0.2, 10.0)


def test_a_silence_in_a_known_blind_cell_is_kept_at_low_priority() -> None:
    blind = learn_blind_cells([(39.1, 35.6)])  # same cell as the default contacts
    events = signal_loss_events(contacts([10, 310], [10_000, 10_000]), 310, blind)
    assert [(e.kind, e.priority) for e in events] == [("signal_loss", "low")]


def test_a_silence_outside_the_blind_cells_stays_high_priority() -> None:
    blind = learn_blind_cells([(40.6, 35.6)])  # one cell row further north
    events = signal_loss_events(contacts([10, 310], [10_000, 10_000]), 310, blind)
    assert [e.priority for e in events] == ["high"]


def headings(headings_deg: list[float], step_s: int = 10) -> pd.DataFrame:
    """One airborne aircraft reporting the given headings, one report every step_s."""
    return pd.DataFrame(
        {
            "icao24": ["4b1805"] * len(headings_deg),
            "snapshot_time_s": [step_s * (i + 1) for i in range(len(headings_deg))],
            "on_ground": [False] * len(headings_deg),
            "true_track_deg": pd.array(headings_deg, dtype="Float64"),
        }
    )


def turning(start_deg: float, turn_per_report_deg: float, reports: int) -> list[float]:
    return [(start_deg + turn_per_report_deg * i) % 360 for i in range(reports)]


@pytest.mark.parametrize(
    ("from_deg", "to_deg", "turn_deg"),
    [(350, 10, 20), (10, 350, -20), (90, 120, 30), (120, 90, -30), (0, 180, -180)],
)
def test_heading_change_takes_the_short_way_across_north(
    from_deg: float, to_deg: float, turn_deg: float
) -> None:
    assert heading_change_deg(from_deg, to_deg) == turn_deg


def test_flying_straight_across_north_is_not_circling() -> None:
    # 359 -> 1 -> 359 ... would look like a full lap per report without the short way.
    assert circling_events(headings([359, 1] * 30)) == []


def test_a_full_lap_within_the_window_is_one_event() -> None:
    # 3 deg/s: 30 deg every 10 s, 360 deg after 12 reports (120 s).
    events = circling_events(headings(turning(90, 30, 15)))
    assert [(e.time_s, e.kind, e.detail) for e in events] == [
        (130, "circling", "turned 360 deg right in 300 s")
    ]


def test_a_left_lap_is_circling_too() -> None:
    events = circling_events(headings(turning(90, -30, 15)))
    assert [e.detail for e in events] == ["turned 360 deg left in 300 s"]


def test_a_long_holding_is_one_event_not_one_per_lap() -> None:
    assert len(circling_events(headings(turning(0, 30, 120)))) == 1


def test_a_slow_turn_spread_over_more_than_the_window_is_not_circling() -> None:
    # 1 deg/s: only 300 deg in any 5-minute window.
    assert circling_events(headings(turning(0, 10, 60))) == []


def test_zigzag_turns_cancel_out() -> None:
    assert circling_events(headings([90, 120, 90, 60, 90] * 12)) == []


def test_the_turn_across_a_long_silence_is_not_counted() -> None:
    # Reports 60 s apart, 90 deg each: unknown what happened in between.
    assert circling_events(headings(turning(0, 90, 6), step_s=60)) == []


def test_irregular_report_times_do_not_split_one_dive_into_two_alarms() -> None:
    # Real OpenSky reports arrive 2-24 s apart. With these times the oldest report inside
    # the 60 s window jumps forward, so the window loss dips under 1500 m for a report
    # while the aircraft keeps diving at 30 m/s.
    times_s = [10, 28, 43, 54, 74, 93, 106, 112, 117, 124, 141, 146, 166]
    history = pd.DataFrame(
        {
            "icao24": ["4b1805"] * len(times_s),
            "snapshot_time_s": times_s,
            "baro_altitude_m": [10_000.0 - 30 * (t - 10) for t in times_s],
            "vertical_rate_mps": [-30.0] * len(times_s),
        }
    )
    assert len(altitude_loss_events(history)) == 1


def racetrack_deg(time_s: int) -> float:
    """Heading in a standard holding: 60 s straight, 60 s turning at 3 deg/s, twice a lap."""
    phase_s = (time_s - 10) % 240
    in_turns_s = min(max(phase_s - 60, 0), 60) + min(max(phase_s - 180, 0), 60)
    laps = (time_s - 10) // 240
    return (3 * in_turns_s + 360 * laps) % 360


def test_a_report_gap_does_not_split_one_holding_into_two_alarms() -> None:
    # A 40 s gap in a turn: its 120 deg are not counted, so the 5-minute window briefly
    # holds less than a lap while the aircraft is still holding.
    times_s = [t for t in range(10, 1210, 10) if not 200 < t < 240]
    history = headings([racetrack_deg(t) for t in times_s])
    history["snapshot_time_s"] = times_s
    assert len(circling_events(history)) == 1
