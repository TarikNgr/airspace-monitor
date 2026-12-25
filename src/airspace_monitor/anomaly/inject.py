"""Injecting known anomalies into a recorded flight, so that the rules can be scored.

Each function takes one aircraft's history and returns a changed copy together with the
AnomalyEvent a perfect detector would report: the answer key.
"""

import pandas as pd

from airspace_monitor.anomaly.rules import EMERGENCY_SQUAWKS, AnomalyEvent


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
