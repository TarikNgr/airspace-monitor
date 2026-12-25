"""Scoring the anomaly detectors against injected anomalies whose truth we know."""

import math
from dataclasses import dataclass

from airspace_monitor.anomaly.rules import AnomalyEvent

# The slowest rule fires only after a whole window: circling looks back 300 s, so a
# detection up to 300 s from the injected start still belongs to it.
MATCH_TOLERANCE_S = 300


@dataclass(frozen=True)
class Score:
    """How many injected anomalies were found, missed, and how many alarms were wrong."""

    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        """Share of alarms that were real; undefined (nan) when there was no alarm."""
        alarms = self.true_positives + self.false_positives
        return self.true_positives / alarms if alarms else math.nan

    @property
    def recall(self) -> float:
        """Share of real anomalies that raised an alarm; nan when there was none to find."""
        real = self.true_positives + self.false_negatives
        return self.true_positives / real if real else math.nan


def score_events(
    injected: list[AnomalyEvent],
    detected: list[AnomalyEvent],
    tolerance_s: int = MATCH_TOLERANCE_S,
) -> Score:
    """Match each injected anomaly to at most one detection of the same aircraft and kind."""
    unmatched = list(detected)
    true_positives = 0
    for truth in injected:
        for event in unmatched:
            if (
                event.icao24 == truth.icao24
                and event.kind == truth.kind
                and abs(event.time_s - truth.time_s) <= tolerance_s
            ):
                unmatched.remove(event)  # safe: we leave the inner loop right away
                true_positives += 1
                break
    return Score(true_positives, len(unmatched), len(injected) - true_positives)
