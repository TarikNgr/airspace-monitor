"""Rule-based anomaly detection on one aircraft's recorded history.

A history is the rows of one icao24 from a recording, sorted by snapshot_time_s.
"""

from dataclasses import dataclass

import pandas as pd

# Transponder codes a crew sets in an emergency (ICAO standard).
EMERGENCY_SQUAWKS = {
    "7500": "hijack",
    "7600": "radio_failure",
    "7700": "general_emergency",
}


@dataclass(frozen=True)
class AnomalyEvent:
    """Something unusual one aircraft did, and when it started."""

    icao24: str
    kind: str
    time_s: int
    detail: str


def emergency_squawk_events(history: pd.DataFrame) -> list[AnomalyEvent]:
    """One event each time the aircraft switches to an emergency code, not one per report."""
    events: list[AnomalyEvent] = []
    previous_squawk = None
    for row in history.itertuples():
        if pd.isna(row.squawk):
            continue  # a missing code is "unknown", not a change: keep the previous one
        squawk = row.squawk
        if squawk in EMERGENCY_SQUAWKS and squawk != previous_squawk:
            events.append(
                AnomalyEvent(row.icao24, EMERGENCY_SQUAWKS[squawk], row.snapshot_time_s, squawk)
            )
        previous_squawk = squawk
    return events
