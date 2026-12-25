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


# Emergency descent (e.g. cabin pressure loss) is about 6000 ft/min = 30 m/s. In the 1-hour
# recording 99 % of airborne reports descend slower than 12.7 m/s and none reaches 30 m/s.
# Losing 1500 m within 60 s means at least 25 m/s, held for a whole minute.
MIN_ALTITUDE_LOSS_M = 1500.0
ALTITUDE_LOSS_WINDOW_S = 60
# The aircraft's own vertical rate must agree. Real recordings contain one-off barometric
# altitude glitches (e.g. 2453 m -> 571 m -> 2164 m) while the vertical rate stays normal.
MIN_CONFIRMING_DESCENT_MPS = 15.0


def altitude_loss_events(history: pd.DataFrame) -> list[AnomalyEvent]:
    """One event when the barometric altitude falls MIN_ALTITUDE_LOSS_M within the window.

    Two independent signals must agree: the altitude itself has fallen over a whole window,
    and the reported vertical rate says the aircraft is descending fast. A single glitch
    in either one cannot raise an alarm.
    """
    known = history.dropna(subset=["baro_altitude_m", "vertical_rate_mps"])
    rates_mps = known["vertical_rate_mps"].to_numpy()
    times_s = known["snapshot_time_s"].to_numpy()
    altitudes_m = known["baro_altitude_m"].to_numpy()
    events: list[AnomalyEvent] = []
    window_start = 0
    in_descent = False
    for i in range(len(times_s)):
        # Slide the window start forward until it holds only the last ALTITUDE_LOSS_WINDOW_S.
        while times_s[i] - times_s[window_start] > ALTITUDE_LOSS_WINDOW_S:
            window_start += 1
        loss_m = altitudes_m[window_start : i + 1].max() - altitudes_m[i]
        descending = loss_m >= MIN_ALTITUDE_LOSS_M and rates_mps[i] <= -MIN_CONFIRMING_DESCENT_MPS
        if descending and not in_descent:
            icao24 = known["icao24"].iloc[i]
            detail = f"lost {loss_m:.0f} m in {ALTITUDE_LOSS_WINDOW_S} s"
            events.append(AnomalyEvent(icao24, "altitude_loss", int(times_s[i]), detail))
        in_descent = descending
    return events
