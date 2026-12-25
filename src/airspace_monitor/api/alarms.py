"""Alarms for the map: the Phase 4 rules run on a recording, timed as a live system sees them."""

import pandas as pd

from airspace_monitor.anomaly.rules import (
    MIN_SILENCE_S,
    AnomalyEvent,
    altitude_loss_events,
    circling_events,
    emergency_squawk_events,
    signal_loss_events,
)


def known_at_s(event: AnomalyEvent) -> int:
    """When a live system could raise the alarm.

    A signal loss is dated at the last report before the silence, but it is only a loss
    once the silence has lasted MIN_SILENCE_S. Every other rule fires on the report itself.
    """
    if event.kind == "signal_loss":
        return event.time_s + MIN_SILENCE_S
    return event.time_s


def session_alarms(frame: pd.DataFrame) -> list[AnomalyEvent]:
    """Run every rule on every aircraft of a recording, in the order a live system would alarm."""
    end_time_s = int(frame["snapshot_time_s"].max())
    events: list[AnomalyEvent] = []
    for _, history in frame.groupby("icao24"):
        events += emergency_squawk_events(history)
        events += altitude_loss_events(history)
        events += circling_events(history)
        events += signal_loss_events(history, end_time_s)
    return sorted(events, key=known_at_s)


# Alarm levels as in cockpit alerting (FAA AC 25.1322): what the operator must do, how fast.
WARNING = "warning"  # act now
CAUTION = "caution"  # be aware: check it, action may follow
ADVISORY = "advisory"  # for information, no action expected

SEVERITY_BY_KIND = {
    "hijack": WARNING,
    "general_emergency": WARNING,
    "altitude_loss": WARNING,
    "radio_failure": CAUTION,
    "signal_loss": CAUTION,
    "circling": ADVISORY,
}


def severity(event: AnomalyEvent) -> str:
    """How urgent an alarm is. A silence in a known coverage gap is only advisory."""
    if event.kind == "signal_loss" and event.priority == "low":
        return ADVISORY
    return SEVERITY_BY_KIND[event.kind]
