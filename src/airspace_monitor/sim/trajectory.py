"""Synthetic flights with a known true path (ground truth), to measure the tracker against.

Everything is in the local ENU frame (ADR 0001): east and north in metres.
"""

import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    """Where an aircraft truly is, and how fast it moves, at one moment."""

    time_s: float
    east_m: float
    north_m: float
    vel_east_mps: float
    vel_north_mps: float


def fly_straight(start: State, duration_s: float, dt_s: float) -> list[State]:
    """States every `dt_s` seconds after `start`, flying at constant velocity."""
    states: list[State] = []
    current = start
    for _ in range(round(duration_s / dt_s)):
        current = State(
            time_s=current.time_s + dt_s,
            east_m=current.east_m + current.vel_east_mps * dt_s,
            north_m=current.north_m + current.vel_north_mps * dt_s,
            vel_east_mps=current.vel_east_mps,
            vel_north_mps=current.vel_north_mps,
        )
        states.append(current)
    return states


def fly_turn(start: State, turn_rate_dps: float, duration_s: float, dt_s: float) -> list[State]:
    """States every `dt_s` seconds after `start`, turning at a constant rate.

    Positive `turn_rate_dps` turns left (counter-clockwise seen from above), negative right.
    Airliners usually turn at 3 deg/s: a full circle in 2 minutes.
    """
    if turn_rate_dps == 0:
        return fly_straight(start, duration_s, dt_s)
    omega_rps = math.radians(turn_rate_dps)
    sin_wt = math.sin(omega_rps * dt_s)
    cos_wt = math.cos(omega_rps * dt_s)
    states: list[State] = []
    current = start
    for _ in range(round(duration_s / dt_s)):
        ve_mps, vn_mps = current.vel_east_mps, current.vel_north_mps
        current = State(
            time_s=current.time_s + dt_s,
            # Exact point on the circular arc after dt_s (not a straight-line step).
            east_m=current.east_m + (sin_wt * ve_mps - (1 - cos_wt) * vn_mps) / omega_rps,
            north_m=current.north_m + ((1 - cos_wt) * ve_mps + sin_wt * vn_mps) / omega_rps,
            # The velocity keeps its length (the speed) and rotates by omega x dt.
            vel_east_mps=cos_wt * ve_mps - sin_wt * vn_mps,
            vel_north_mps=sin_wt * ve_mps + cos_wt * vn_mps,
        )
        states.append(current)
    return states


@dataclass(frozen=True)
class Measurement:
    """What a sensor reports: true position plus noise. No velocity: the tracker estimates it."""

    time_s: float
    east_m: float
    north_m: float


def measure(truth: list[State], noise_std_m: float, seed: int) -> list[Measurement]:
    """Noisy position reports of `truth`: Gaussian noise with `noise_std_m` on each axis.

    The same `seed` always gives the same noise, so every experiment can be repeated exactly.
    """
    rng = random.Random(seed)
    return [
        Measurement(
            time_s=state.time_s,
            east_m=state.east_m + rng.gauss(0.0, noise_std_m),
            north_m=state.north_m + rng.gauss(0.0, noise_std_m),
        )
        for state in truth
    ]
