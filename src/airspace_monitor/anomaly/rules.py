"""Rule-based anomaly detection on one aircraft's recorded history.

A history is the rows of one icao24 from a recording, sorted by snapshot_time_s.
"""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from airspace_monitor.anomaly.coverage import Cell, cell_of
from airspace_monitor.ingest.opensky import TURKEY_BBOX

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
    # "high" goes to the operator's screen; "low" is kept for review but does not alert,
    # e.g. a silence where our receivers are known not to see.
    priority: str = "high"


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
        # Hysteresis: once started, the episode lasts while the vertical rate still confirms
        # the descent. Irregular report times make the 60 s window loss dip below the
        # threshold for a single report, which must not end the dive and start a new one.
        in_descent = descending or (in_descent and rates_mps[i] <= -MIN_CONFIRMING_DESCENT_MPS)
    return events


# Reports come every 10 s; a 2-minute silence is 12 missed reports in a row, not a dropout.
MIN_SILENCE_S = 120
# Radio horizon at 3000 m is about 4.12 * sqrt(3000) = 225 km, so a receiver should see it.
# Below that, aircraft near airports drop under the horizon or land.
MIN_SILENCE_ALTITUDE_M = 3000.0
# At 250 m/s a 2-minute silence covers 30 km: closer to the box edge it may have left and
# come back.
MIN_EDGE_DISTANCE_KM = 50.0
KM_PER_DEG_LAT = 111.0


def edge_distance_km(latitude_deg: float, longitude_deg: float) -> float:
    """Distance from a point to the nearest edge of the Turkey recording box."""
    km_per_deg_lon = KM_PER_DEG_LAT * math.cos(math.radians(latitude_deg))
    return min(
        (latitude_deg - TURKEY_BBOX["lamin"]) * KM_PER_DEG_LAT,
        (TURKEY_BBOX["lamax"] - latitude_deg) * KM_PER_DEG_LAT,
        (longitude_deg - TURKEY_BBOX["lomin"]) * km_per_deg_lon,
        (TURKEY_BBOX["lomax"] - longitude_deg) * km_per_deg_lon,
    )


def signal_loss_events(
    history: pd.DataFrame, end_time_s: int, blind_cells: frozenset[Cell] = frozenset()
) -> list[AnomalyEvent]:
    """One event for each long silence of an airborne aircraft.

    end_time_s is when the recording ends (or "now" in live mode): an aircraft that never
    comes back is silent from its last contact until then. A silence that starts in one of
    blind_cells is still reported, at low priority: a real switch-off there is not lost.
    """
    airborne = history[~history["on_ground"]]
    events: list[AnomalyEvent] = []
    rows = list(airborne.itertuples())
    for i, before in enumerate(rows):
        # After the last contact there is no next report: the silence runs until end_time_s.
        next_time_s = rows[i + 1].snapshot_time_s if i + 1 < len(rows) else end_time_s
        silence_s = next_time_s - before.snapshot_time_s
        if (
            silence_s >= MIN_SILENCE_S
            and pd.notna(before.baro_altitude_m)
            and before.baro_altitude_m >= MIN_SILENCE_ALTITUDE_M
            and edge_distance_km(before.latitude_deg, before.longitude_deg) >= MIN_EDGE_DISTANCE_KM
        ):
            detail = f"silent for {silence_s} s at {before.baro_altitude_m:.0f} m"
            known_gap = cell_of(before.latitude_deg, before.longitude_deg) in blind_cells
            priority = "low" if known_gap else "high"
            time_s = int(before.snapshot_time_s)
            events.append(AnomalyEvent(before.icao24, "signal_loss", time_s, detail, priority))
    return events


# Standard holding pattern: 1-minute legs joined by two 180 deg turns at 3 deg/s, so one
# 360 deg lap takes about 4 minutes. A 5-minute window always holds a whole lap.
CIRCLING_WINDOW_S = 300
# One full lap. In the 1-hour recording no aircraft turned more than 302 deg in 5 minutes.
MIN_CIRCLING_TURN_DEG = 360.0
# Reports 10 s apart in a 3 deg/s turn differ by 30 deg. After a longer silence the turn
# between them is ambiguous (it may be more than 180 deg), so it is not counted.
MAX_HEADING_GAP_S = 30
# Hysteresis: a circle that has started ends only when the window holds less than half a
# lap. A report gap (its turn is not counted) must not split one holding into two alarms.
CIRCLING_EXIT_TURN_DEG = 180.0


def heading_change_deg(from_deg: float, to_deg: float) -> float:
    """Signed turn between two headings in [-180, 180): + is clockwise (right), - is left."""
    return (to_deg - from_deg + 180) % 360 - 180


def cumulative_turn_deg(times_s: np.ndarray, headings_deg: np.ndarray) -> np.ndarray:
    """Signed turn from the first report up to each report.

    The turn inside any window is then a difference of two entries. The turn across a
    gap longer than MAX_HEADING_GAP_S is unknown and counted as 0.
    """
    total_turn_deg = np.zeros(len(times_s))
    for i in range(1, len(times_s)):
        turn_deg = heading_change_deg(headings_deg[i - 1], headings_deg[i])
        if times_s[i] - times_s[i - 1] > MAX_HEADING_GAP_S:
            turn_deg = 0.0
        total_turn_deg[i] = total_turn_deg[i - 1] + turn_deg
    return total_turn_deg


def circling_events(history: pd.DataFrame) -> list[AnomalyEvent]:
    """One event when the aircraft turns a full lap within CIRCLING_WINDOW_S."""
    known = history[~history["on_ground"]].dropna(subset=["true_track_deg"])
    times_s = known["snapshot_time_s"].to_numpy()
    headings_deg = known["true_track_deg"].to_numpy(dtype=float)
    total_turn_deg = cumulative_turn_deg(times_s, headings_deg)
    events: list[AnomalyEvent] = []
    window_start = 0
    in_circle = False
    for i in range(len(times_s)):
        while times_s[i] - times_s[window_start] > CIRCLING_WINDOW_S:
            window_start += 1
        turned_deg = total_turn_deg[i] - total_turn_deg[window_start]
        circling = abs(turned_deg) >= MIN_CIRCLING_TURN_DEG
        if circling and not in_circle:
            direction = "right" if turned_deg > 0 else "left"
            detail = f"turned {abs(turned_deg):.0f} deg {direction} in {CIRCLING_WINDOW_S} s"
            events.append(
                AnomalyEvent(known["icao24"].iloc[i], "circling", int(times_s[i]), detail)
            )
        in_circle = circling or (in_circle and abs(turned_deg) >= CIRCLING_EXIT_TURN_DEG)
    return events
