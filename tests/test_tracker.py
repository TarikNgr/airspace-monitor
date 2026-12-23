"""Tests for track management: start, confirm, coast and delete."""

import numpy as np

from airspace_monitor.sim.trajectory import State, fly_straight, measure
from airspace_monitor.tracking.metrics import position_rmse_m
from airspace_monitor.tracking.tracker import CONFIRMED_MAX_COAST_S, Tracker


def two_aircraft(step: int) -> list[tuple[float, float]]:
    """One aircraft flying east, one flying south, 20 km apart."""
    return [(step * 2000.0, 0.0), (0.0, 20000.0 - step * 1500.0)]


def test_tracks_are_confirmed_on_the_third_report_and_keep_their_ids() -> None:
    tracker = Tracker(measurement_std_m=50, accel_std_mps2=1)

    for step in (1, 2):
        tracker.step(step * 10.0, two_aircraft(step))
        assert tracker.confirmed_tracks() == []
    tracker.step(30.0, two_aircraft(3))

    assert [t.track_id for t in tracker.confirmed_tracks()] == [1, 2]


def test_step_tells_which_track_each_report_went_to() -> None:
    tracker = Tracker(measurement_std_m=50, accel_std_mps2=1)

    first = tracker.step(10.0, two_aircraft(1))
    second = tracker.step(20.0, two_aircraft(2))

    assert first == {0: 1, 1: 2}
    assert second == {0: 1, 1: 2}


def test_a_one_off_report_is_never_confirmed_and_is_dropped() -> None:
    tracker = Tracker(measurement_std_m=50, accel_std_mps2=1)

    for step in range(1, 6):
        reports = two_aircraft(step)
        if step == 3:
            reports.append((90000.0, 90000.0))  # clutter, seen once
        tracker.step(step * 10.0, reports)

    assert [t.track_id for t in tracker.tracks] == [1, 2]


def test_a_confirmed_track_coasts_for_a_while_then_is_deleted() -> None:
    tracker = Tracker(measurement_std_m=50, accel_std_mps2=1)
    for step in range(1, 4):
        tracker.step(step * 10.0, [(step * 2000.0, 0.0)])

    tracker.step(30.0 + CONFIRMED_MAX_COAST_S, [])  # quiet, but not too long yet
    assert [t.track_id for t in tracker.tracks] == [1]
    assert tracker.tracks[0].kf.x[0] > 6000  # still moving on its predicted path

    tracker.step(40.0 + CONFIRMED_MAX_COAST_S, [])
    assert tracker.tracks == []


def test_one_noisy_aircraft_gives_one_track_closer_than_the_raw_reports() -> None:
    truth = fly_straight(State(0.0, 0.0, 0.0, 200.0, 0.0), duration_s=1200, dt_s=10)
    reports = measure(truth, noise_std_m=50, seed=3)
    tracker = Tracker(measurement_std_m=50, accel_std_mps2=0.05)

    estimates_m = []
    for report in reports:
        tracker.step(report.time_s, [(report.east_m, report.north_m)])
        estimates_m.append(tracker.tracks[0].kf.x[:2].copy())

    true_m = np.array([[s.east_m, s.north_m] for s in truth])
    raw_m = np.array([[r.east_m, r.north_m] for r in reports])
    assert [t.track_id for t in tracker.tracks] == [1]
    assert position_rmse_m(np.array(estimates_m), true_m) < 0.7 * position_rmse_m(raw_m, true_m)
