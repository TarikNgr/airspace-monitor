"""Tests for replaying a recorded session."""

from dataclasses import replace

import pandas as pd
import pytest

from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.replay import iter_snapshots, replay
from airspace_monitor.ingest.storage import states_to_frame

PLANE = parse_state([
    "4b1805", "THY1234 ", "Turkey", 100, 100, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
])  # fmt: skip
OTHER = replace(PLANE, icao24="abc123")

# Three snapshots, deliberately stored out of order: 110 s, 100 s (two aircraft), 124 s.
FRAME = pd.concat(
    [
        states_to_frame([PLANE], snapshot_time_s=110),
        states_to_frame([PLANE, OTHER], snapshot_time_s=100),
        states_to_frame([PLANE], snapshot_time_s=124),
    ],
    ignore_index=True,
)


def test_iter_snapshots_groups_rows_in_time_order() -> None:
    snapshots = [(t, len(rows)) for t, rows in iter_snapshots(FRAME)]

    assert snapshots == [(100, 2), (110, 1), (124, 1)]


def test_real_time_replay_waits_the_recorded_gaps() -> None:
    sleeps: list[float] = []
    seen: list[int] = []

    count = replay(FRAME, lambda t, rows: seen.append(t), speed=1.0, sleep=sleeps.append)

    assert count == 3
    assert seen == [100, 110, 124]
    assert sleeps == [10.0, 14.0]


def test_fast_replay_divides_the_gaps() -> None:
    sleeps: list[float] = []

    replay(FRAME, lambda t, rows: None, speed=10.0, sleep=sleeps.append)

    assert sleeps == pytest.approx([1.0, 1.4])


def test_speed_zero_does_not_wait() -> None:
    sleeps: list[float] = []

    count = replay(FRAME, lambda t, rows: None, speed=0.0, sleep=sleeps.append)

    assert count == 3
    assert sleeps == []


def test_negative_speed_is_rejected() -> None:
    with pytest.raises(ValueError):
        replay(FRAME, lambda t, rows: None, speed=-1.0)


def test_aircraft_recorded_twice_in_a_snapshot_is_replayed_once() -> None:
    doubled = pd.concat(
        [states_to_frame([PLANE, OTHER], 100), states_to_frame([PLANE, OTHER], 100)],
        ignore_index=True,
    )

    snapshots = [(t, len(rows)) for t, rows in iter_snapshots(doubled)]

    assert snapshots == [(100, 2)]
