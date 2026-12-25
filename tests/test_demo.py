"""Tests for the synthetic demo recording that ships instead of OpenSky data."""

import string
from pathlib import Path

import pandas as pd

from airspace_monitor.anomaly.metrics import score_events
from airspace_monitor.anomaly.rules import (
    AnomalyEvent,
    altitude_loss_events,
    circling_events,
    emergency_squawk_events,
    signal_loss_events,
)
from airspace_monitor.ingest.opensky import TURKEY_BBOX
from airspace_monitor.ingest.storage import SCHEMA, read_session
from airspace_monitor.sim.demo import (
    DURATION_S,
    N_ORDINARY,
    START_TIME_S,
    demo_session,
    write_demo_session,
)


def all_rule_events(frame: pd.DataFrame) -> list[AnomalyEvent]:
    """Run every Phase 4 rule on every aircraft of the recording."""
    end_time_s = START_TIME_S + DURATION_S
    events: list[AnomalyEvent] = []
    for _, history in frame.groupby("icao24"):
        events += emergency_squawk_events(history)
        events += altitude_loss_events(history)
        events += circling_events(history)
        events += signal_loss_events(history, end_time_s)
    return events


def test_the_same_seed_gives_the_same_recording() -> None:
    first, first_truth = demo_session(seed=7)
    second, second_truth = demo_session(seed=7)
    pd.testing.assert_frame_equal(first, second)
    assert first_truth == second_truth


def test_a_different_seed_gives_different_traffic() -> None:
    first, _ = demo_session(seed=7)
    second, _ = demo_session(seed=8)
    assert not first["latitude_deg"].equals(second["latitude_deg"])


def test_no_identifier_can_belong_to_a_real_aircraft() -> None:
    frame, _ = demo_session()
    hex_digits = set(string.hexdigits)
    # A real icao24 is six hex digits; each of ours has a letter that is not one.
    assert all(not set(icao24) <= hex_digits for icao24 in frame["icao24"].unique())


def test_every_report_is_inside_the_turkey_box() -> None:
    frame, _ = demo_session()
    assert frame["latitude_deg"].between(TURKEY_BBOX["lamin"], TURKEY_BBOX["lamax"]).all()
    assert frame["longitude_deg"].between(TURKEY_BBOX["lomin"], TURKEY_BBOX["lomax"]).all()


def test_the_recording_has_the_recorders_columns_and_types() -> None:
    frame, _ = demo_session()
    assert {column: str(dtype) for column, dtype in frame.dtypes.items()} == SCHEMA


def test_ordinary_and_anomalous_aircraft_are_all_there() -> None:
    frame, truth = demo_session()
    assert frame["icao24"].nunique() == N_ORDINARY + len(truth)
    assert sorted(event.kind for event in truth) == [
        "altitude_loss",
        "circling",
        "general_emergency",
        "signal_loss",
    ]


def test_ordinary_traffic_also_climbs_and_descends() -> None:
    # Otherwise "no false alarms" below would only prove that level flight is quiet.
    frame, _ = demo_session()
    rates_mps = frame.groupby("icao24")["vertical_rate_mps"].first()
    assert (rates_mps > 0).any()
    assert (rates_mps < 0).any()


def test_the_rules_find_every_injected_anomaly_and_nothing_else() -> None:
    frame, truth = demo_session()
    score = score_events(truth, all_rule_events(frame))
    assert (score.true_positives, score.false_positives, score.false_negatives) == (4, 0, 0)


def test_the_files_read_back_as_the_same_recording(tmp_path: Path) -> None:
    paths = write_demo_session(tmp_path / "demo")
    frame, _ = demo_session()
    # 15 minutes in 5-minute parts, named like the recorder names them.
    assert [path.name for path in paths] == [
        "part-0001.parquet",
        "part-0002.parquet",
        "part-0003.parquet",
    ]
    pd.testing.assert_frame_equal(read_session(tmp_path / "demo"), frame)


def test_the_committed_sample_matches_the_generator() -> None:
    # If demo.py changes and nobody regenerates the files, the repo ships a stale demo.
    committed = read_session(Path("data/sample/demo"))
    pd.testing.assert_frame_equal(committed, demo_session()[0])
