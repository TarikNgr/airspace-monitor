"""Tests for gating and nearest-neighbour data association."""

import pytest

from airspace_monitor.tracking.association import GATE_MAHALANOBIS_SQ, associate_nearest
from airspace_monitor.tracking.kalman import ConstantVelocityKalman


def track_at(east_m: float, north_m: float = 0.0) -> ConstantVelocityKalman:
    """A fresh track: position known to 50 m, plus 50 m sensor noise (S = 70.7 m per axis)."""
    return ConstantVelocityKalman(east_m, north_m, measurement_std_m=50, accel_std_mps2=1)


def test_mahalanobis_distance_is_measured_in_units_of_uncertainty() -> None:
    track = track_at(0)

    # S = 2 x 50^2 = 5000 m^2 per axis, so 100 m away scores 100^2 / 5000 = 2.
    assert track.mahalanobis_sq(100, 0) == pytest.approx(2.0)
    assert track.mahalanobis_sq(0, -100) == pytest.approx(2.0)
    assert track.mahalanobis_sq(300, 0) == pytest.approx(18.0)


def test_an_uncertain_track_has_a_wider_gate() -> None:
    track = track_at(0)
    settled_sq = track.mahalanobis_sq(300, 0)

    track.predict(10)  # speed still unknown: the aircraft could be anywhere within ~3 km

    assert settled_sq > GATE_MAHALANOBIS_SQ
    assert track.mahalanobis_sq(300, 0) < GATE_MAHALANOBIS_SQ


def test_each_track_gets_its_own_report_and_far_reports_are_left_over() -> None:
    tracks = [track_at(0), track_at(1000)]
    reports_m = [(1040.0, 10.0), (5000.0, 5000.0), (30.0, -20.0)]

    result = associate_nearest(tracks, reports_m)

    assert result.pairs == [(0, 2), (1, 0)]
    assert result.unmatched_tracks == []
    assert result.unmatched_reports == [1]


def test_a_report_is_given_to_one_track_only() -> None:
    tracks = [track_at(0), track_at(60)]

    result = associate_nearest(tracks, [(50.0, 0.0)])

    assert result.pairs == [(1, 0)]  # the closer track wins
    assert result.unmatched_tracks == [0]


def test_greedy_choice_can_leave_a_track_unmatched() -> None:
    # Known limit of greedy nearest neighbour: b takes the report at 100 m (the closest pair),
    # so a has nothing left inside its gate. Matching a-100 and b-220 would have served both.
    # Global nearest neighbour (GNN) fixes this; when it is added, this expectation changes.
    a, b = track_at(0), track_at(150)

    result = associate_nearest([a, b], [(100.0, 0.0), (220.0, 0.0)])

    assert result.pairs == [(1, 0)]
    assert result.unmatched_tracks == [0]
    assert result.unmatched_reports == [1]


def test_no_tracks_or_no_reports() -> None:
    assert associate_nearest([], [(0.0, 0.0)]).unmatched_reports == [0]
    assert associate_nearest([track_at(0)], []).unmatched_tracks == [0]
