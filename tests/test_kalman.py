"""Tests for the constant-velocity Kalman filter."""

import math

import numpy as np
import pytest

from airspace_monitor.sim.trajectory import State, fly_straight, measure
from airspace_monitor.tracking.kalman import (
    ConstantVelocityKalman,
    process_noise,
    transition_matrix,
)

EASTBOUND = State(time_s=0.0, east_m=0.0, north_m=0.0, vel_east_mps=200.0, vel_north_mps=-50.0)


def run_filter(
    truth: list[State], noise_std_m: float, accel_std_mps2: float, seed: int = 1
) -> tuple[float, float]:
    """RMSE of the raw reports and of the filter, against the truth (first report skipped)."""
    reports = measure(truth, noise_std_m, seed)
    kf = ConstantVelocityKalman(reports[0].east_m, reports[0].north_m, noise_std_m, accel_std_mps2)
    raw_sq, filtered_sq = [], []
    for true, previous, report in zip(truth[1:], reports, reports[1:], strict=False):
        kf.predict(report.time_s - previous.time_s)
        kf.update(report.east_m, report.north_m)
        raw_sq.append((report.east_m - true.east_m) ** 2 + (report.north_m - true.north_m) ** 2)
        filtered_sq.append((kf.x[0] - true.east_m) ** 2 + (kf.x[1] - true.north_m) ** 2)
    return math.sqrt(np.mean(raw_sq)), math.sqrt(np.mean(filtered_sq))


def test_transition_matches_the_straight_flight_generator() -> None:
    start = np.array([EASTBOUND.east_m, EASTBOUND.north_m, 200.0, -50.0])
    step = fly_straight(EASTBOUND, duration_s=10, dt_s=10)[0]

    moved = transition_matrix(10) @ start

    assert moved == pytest.approx([step.east_m, step.north_m, 200.0, -50.0])


def test_process_noise_comes_from_an_unknown_constant_acceleration() -> None:
    # An acceleration a over dt moves (position, velocity) by g * a with g = (dt^2 / 2, dt),
    # so one axis of Q is std^2 * g g^T. The position-velocity term is positive: a push
    # forward moves the aircraft forward and speeds it up.
    g = np.array([10**2 / 2, 10])
    one_axis = 2**2 * np.outer(g, g)

    q = process_noise(10, accel_std_mps2=2)

    assert q[np.ix_([0, 2], [0, 2])] == pytest.approx(one_axis)  # east axis
    assert q[np.ix_([1, 3], [1, 3])] == pytest.approx(one_axis)  # north axis
    assert q[0, 1] == q[0, 3] == q[1, 2] == 0  # east and north do not affect each other


def test_process_noise_is_symmetric_and_zero_for_no_time() -> None:
    q = process_noise(10, accel_std_mps2=2)

    assert np.allclose(q, q.T)
    assert np.all(np.linalg.eigvalsh(q) >= -1e-9)  # a covariance is never negative
    assert np.allclose(process_noise(0, accel_std_mps2=2), 0)


def test_predict_grows_and_update_shrinks_the_uncertainty() -> None:
    kf = ConstantVelocityKalman(0, 0, measurement_std_m=50, accel_std_mps2=1)
    start = np.trace(kf.P)

    kf.predict(10)
    after_predict = np.trace(kf.P)
    kf.update(2000, 0)

    assert after_predict > start
    assert np.trace(kf.P) < after_predict


def test_velocity_is_found_from_positions_alone() -> None:
    kf = ConstantVelocityKalman(0, 0, measurement_std_m=50, accel_std_mps2=1)

    kf.predict(10)
    kf.update(2000, 0)

    assert kf.x[2] == pytest.approx(200, abs=2)
    assert kf.x[3] == pytest.approx(0, abs=1e-9)


def test_without_noise_the_filter_locks_onto_the_true_path() -> None:
    truth = fly_straight(EASTBOUND, duration_s=600, dt_s=10)
    kf = ConstantVelocityKalman(0, 0, measurement_std_m=1, accel_std_mps2=0.1)

    for state in truth:
        kf.predict(10)
        kf.update(state.east_m, state.north_m)

    assert kf.x == pytest.approx([truth[-1].east_m, truth[-1].north_m, 200, -50], abs=0.5)


def test_filter_beats_raw_reports_by_30_percent_on_a_straight_flight() -> None:
    # NFR-4: at least 30 % lower position RMSE than the raw measurements.
    truth = fly_straight(EASTBOUND, duration_s=1200, dt_s=10)

    raw_rmse_m, filtered_rmse_m = run_filter(truth, noise_std_m=50, accel_std_mps2=0.05)

    assert filtered_rmse_m < 0.7 * raw_rmse_m
