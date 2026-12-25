"""Injecting known anomalies into a recorded flight, so that the rules can be scored.

Each function takes one aircraft's history and returns a changed copy together with the
AnomalyEvent a perfect detector would report: the answer key.
"""

import math

import numpy as np
import pandas as pd

from airspace_monitor.anomaly.rules import EMERGENCY_SQUAWKS, KM_PER_DEG_LAT, AnomalyEvent

# A standard rate turn: 3 deg/s, one full lap every 2 minutes.
STANDARD_TURN_RATE_DPS = 3.0


def inject_silence(
    history: pd.DataFrame, start_s: int, duration_s: int
) -> tuple[pd.DataFrame, AnomalyEvent]:
    """The transponder goes quiet: delete every report in [start_s, start_s + duration_s)."""
    times_s = history["snapshot_time_s"]
    silent = (times_s >= start_s) & (times_s < start_s + duration_s)
    icao24 = history["icao24"].iloc[0]
    truth = AnomalyEvent(icao24, "signal_loss", start_s, f"injected {duration_s} s silence")
    return history[~silent], truth


def inject_squawk(
    history: pd.DataFrame, start_s: int, squawk: str = "7700"
) -> tuple[pd.DataFrame, AnomalyEvent]:
    """The crew sets an emergency code at start_s and keeps it until the end."""
    changed = history.copy()
    changed.loc[changed["snapshot_time_s"] >= start_s, "squawk"] = squawk
    icao24 = history["icao24"].iloc[0]
    truth = AnomalyEvent(icao24, EMERGENCY_SQUAWKS[squawk], start_s, squawk)
    return changed, truth


def inject_dive(
    history: pd.DataFrame, start_s: int, rate_mps: float, duration_s: int
) -> tuple[pd.DataFrame, AnomalyEvent]:
    """The aircraft descends rate_mps faster for duration_s from start_s and stays lower.

    Emergency descents (e.g. cabin pressure loss) start from level cruise, so inject into
    a cruising aircraft: a climbing one would cancel part of the dive.
    """
    changed = history.copy()
    times_s = changed["snapshot_time_s"]
    # Seconds of diving behind each report: 0 before the start, duration_s after the end.
    dived_s = (times_s - start_s).clip(lower=0, upper=duration_s)
    changed["baro_altitude_m"] = changed["baro_altitude_m"] - rate_mps * dived_s
    diving = (times_s >= start_s) & (times_s < start_s + duration_s)
    changed.loc[diving, "vertical_rate_mps"] = -rate_mps
    icao24 = history["icao24"].iloc[0]
    detail = f"injected {rate_mps:.0f} m/s dive for {duration_s} s"
    return changed, AnomalyEvent(icao24, "altitude_loss", start_s, detail)


def inject_circling(
    history: pd.DataFrame, start_s: int, turn_rate_dps: float = STANDARD_TURN_RATE_DPS
) -> tuple[pd.DataFrame, AnomalyEvent]:
    """From start_s to its last report the aircraft circles at its own speed.

    Heading and position turn together: a nose spinning on a straight track would look
    impossible to anything that compares the two. The circle runs to the end of the
    history, so there is no jump back onto the original track.
    """
    changed = history.copy()
    circling = changed["snapshot_time_s"] >= start_s
    first = changed[circling].iloc[0]
    rate_rad_s = math.radians(turn_rate_dps)
    radius_m = first["velocity_mps"] / rate_rad_s
    start_rad = math.radians(first["true_track_deg"])
    heading_rad = start_rad + rate_rad_s * (
        changed.loc[circling, "snapshot_time_s"] - first["snapshot_time_s"]
    )
    # Integral of the velocity (speed * sin(heading), speed * cos(heading)) along the arc.
    east_m = radius_m * (np.cos(start_rad) - np.cos(heading_rad))
    north_m = radius_m * (np.sin(heading_rad) - np.sin(start_rad))
    # The circle is a few km wide, so a flat-Earth step is accurate enough (ADR 0001).
    m_per_deg_lat = KM_PER_DEG_LAT * 1000
    m_per_deg_lon = m_per_deg_lat * math.cos(math.radians(first["latitude_deg"]))
    changed.loc[circling, "true_track_deg"] = np.degrees(heading_rad) % 360
    changed.loc[circling, "latitude_deg"] = first["latitude_deg"] + north_m / m_per_deg_lat
    changed.loc[circling, "longitude_deg"] = first["longitude_deg"] + east_m / m_per_deg_lon
    icao24 = history["icao24"].iloc[0]
    detail = f"injected {turn_rate_dps:.0f} deg/s circling"
    return changed, AnomalyEvent(icao24, "circling", start_s, detail)
