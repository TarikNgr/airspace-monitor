"""Tests for synthetic flights: the ground truth must follow the physics exactly."""

import math
import statistics

import pytest

from airspace_monitor.sim.trajectory import State, fly_straight, fly_turn, measure

# 200 m/s (720 km/h) towards the east, from the origin.
EASTBOUND = State(time_s=0.0, east_m=0.0, north_m=0.0, vel_east_mps=200.0, vel_north_mps=0.0)


def speed_mps(state: State) -> float:
    return math.hypot(state.vel_east_mps, state.vel_north_mps)


def test_straight_flight_moves_velocity_times_time() -> None:
    path = fly_straight(EASTBOUND, duration_s=60, dt_s=10)

    assert [s.time_s for s in path] == [10, 20, 30, 40, 50, 60]
    assert [s.east_m for s in path] == [2000, 4000, 6000, 8000, 10000, 12000]
    assert all(s.north_m == 0 and s.vel_east_mps == 200 for s in path)


def test_full_turn_comes_back_to_the_start() -> None:
    # 3 deg/s: a full circle takes 120 s.
    end = fly_turn(EASTBOUND, turn_rate_dps=3, duration_s=120, dt_s=10)[-1]

    assert (end.east_m, end.north_m) == pytest.approx((0.0, 0.0), abs=1e-6)
    assert (end.vel_east_mps, end.vel_north_mps) == pytest.approx((200.0, 0.0))


def test_positive_turn_rate_turns_left() -> None:
    # Half a circle to the left from eastbound: now flying west, one diameter to the north.
    end = fly_turn(EASTBOUND, turn_rate_dps=3, duration_s=60, dt_s=10)[-1]
    radius_m = 200 / math.radians(3)

    assert end.north_m == pytest.approx(2 * radius_m)
    assert end.east_m == pytest.approx(0.0, abs=1e-6)
    assert end.vel_east_mps == pytest.approx(-200.0)


def test_turn_keeps_the_speed() -> None:
    path = fly_turn(EASTBOUND, turn_rate_dps=-3, duration_s=90, dt_s=1)

    assert all(speed_mps(s) == pytest.approx(200.0) for s in path)


def test_zero_turn_rate_is_straight_flight() -> None:
    assert fly_turn(EASTBOUND, 0, 60, 10) == fly_straight(EASTBOUND, 60, 10)


def test_same_seed_gives_the_same_noise_and_another_seed_does_not() -> None:
    truth = fly_straight(EASTBOUND, duration_s=60, dt_s=10)

    assert measure(truth, 50, seed=1) == measure(truth, 50, seed=1)
    assert measure(truth, 50, seed=1) != measure(truth, 50, seed=2)


def test_noise_has_the_requested_size_and_no_bias() -> None:
    truth = fly_straight(EASTBOUND, duration_s=100_000, dt_s=10)  # 10 000 reports

    reports = measure(truth, 50, seed=7)
    errors_m = [m.east_m - t.east_m for t, m in zip(truth, reports, strict=True)]

    # The mean of 10 000 errors wobbles by 50 / sqrt(10 000) = 0.5 m; allow 3 times that.
    assert statistics.mean(errors_m) == pytest.approx(0.0, abs=1.5)
    assert statistics.stdev(errors_m) == pytest.approx(50.0, rel=0.05)
    assert [m.time_s for m in reports] == [t.time_s for t in truth]
