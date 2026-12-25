"""Tests for scoring anomaly detections against injected truth."""

import math

import pytest

from airspace_monitor.anomaly.metrics import MATCH_TOLERANCE_S, Score, score_events
from airspace_monitor.anomaly.rules import AnomalyEvent


def event(icao24: str, kind: str, time_s: int) -> AnomalyEvent:
    return AnomalyEvent(icao24, kind, time_s, detail="")


def test_a_detection_of_the_same_aircraft_kind_and_time_is_a_true_positive() -> None:
    score = score_events([event("a", "circling", 100)], [event("a", "circling", 230)])
    assert score == Score(true_positives=1, false_positives=0, false_negatives=0)


@pytest.mark.parametrize(
    "detection",
    [
        event("b", "circling", 100),  # another aircraft
        event("a", "altitude_loss", 100),  # another kind of anomaly
        event("a", "circling", 100 + MATCH_TOLERANCE_S + 1),  # too late
        event("a", "circling", 100 - MATCH_TOLERANCE_S - 1),  # too early
    ],
)
def test_a_detection_that_does_not_match_is_a_false_alarm_and_a_miss(
    detection: AnomalyEvent,
) -> None:
    score = score_events([event("a", "circling", 100)], [detection])
    assert score == Score(true_positives=0, false_positives=1, false_negatives=1)


def test_the_tolerance_edge_still_matches() -> None:
    score = score_events(
        [event("a", "circling", 100)], [event("a", "circling", 100 + MATCH_TOLERANCE_S)]
    )
    assert score.true_positives == 1


def test_a_second_alarm_for_the_same_anomaly_is_a_false_positive() -> None:
    truth = [event("a", "altitude_loss", 100)]
    alarms = [event("a", "altitude_loss", 110), event("a", "altitude_loss", 120)]
    assert score_events(truth, alarms) == Score(1, 1, 0)


def test_one_anomaly_matches_only_one_of_many_alarms() -> None:
    # Three alarms: without the break, removing from the list while looping skips the
    # second alarm and matches the third, counting one anomaly twice.
    truth = [event("a", "altitude_loss", 100)]
    alarms = [event("a", "altitude_loss", t) for t in (110, 120, 130)]
    assert score_events(truth, alarms) == Score(1, 2, 0)


def test_one_detection_cannot_count_for_two_anomalies() -> None:
    truth = [event("a", "altitude_loss", 100), event("a", "altitude_loss", 150)]
    assert score_events(truth, [event("a", "altitude_loss", 120)]) == Score(1, 0, 1)


def test_precision_and_recall_follow_the_counts() -> None:
    score = Score(true_positives=3, false_positives=1, false_negatives=2)
    assert score.precision == pytest.approx(0.75)
    assert score.recall == pytest.approx(0.6)


def test_no_alarms_leaves_precision_undefined_instead_of_perfect() -> None:
    # A rule that never fires must not look perfect in the results table.
    score = score_events([event("a", "circling", 100)], [])
    assert math.isnan(score.precision)
    assert score.recall == 0.0


def test_nothing_to_find_leaves_recall_undefined() -> None:
    assert math.isnan(score_events([], [event("a", "circling", 100)]).recall)
