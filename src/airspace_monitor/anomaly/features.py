"""Per-report features for the Isolation Forest: what the rules look at, without thresholds.

Each feature is measured over the FEATURE_WINDOW_S ending at a report. The model is never
told what an anomaly is; it only learns how ordinary traffic looks on these numbers.
"""

import numpy as np
import pandas as pd

from airspace_monitor.anomaly.rules import CIRCLING_WINDOW_S, cumulative_turn_deg

# One window for every feature: long enough to hold a whole holding-pattern lap.
FEATURE_WINDOW_S = CIRCLING_WINDOW_S
FEATURE_COLUMNS = ["altitude_loss_m", "turn_deg", "silence_s"]


def window_features(history: pd.DataFrame) -> pd.DataFrame:
    """For each airborne report: altitude lost, heading turned, and silence before it."""
    airborne = history[~history["on_ground"]]
    all_times_s = airborne["snapshot_time_s"].to_numpy()
    # Silence is measured on every report: one with a missing value still proves contact.
    silence_s = np.diff(all_times_s, prepend=all_times_s[:1])
    known = (airborne["baro_altitude_m"].notna() & airborne["true_track_deg"].notna()).to_numpy()
    times_s = all_times_s[known]
    silence_s = silence_s[known]
    altitudes_m = airborne["baro_altitude_m"].to_numpy(dtype=float, na_value=np.nan)[known]
    headings_deg = airborne["true_track_deg"].to_numpy(dtype=float, na_value=np.nan)[known]
    total_turn_deg = cumulative_turn_deg(times_s, headings_deg)
    rows = []
    window_start = 0
    for i in range(len(times_s)):
        while times_s[i] - times_s[window_start] > FEATURE_WINDOW_S:
            window_start += 1
        rows.append(
            {
                "icao24": airborne["icao24"].iloc[0],
                "snapshot_time_s": int(times_s[i]),
                "altitude_loss_m": altitudes_m[window_start : i + 1].max() - altitudes_m[i],
                "turn_deg": abs(total_turn_deg[i] - total_turn_deg[window_start]),
                "silence_s": int(silence_s[i]),
            }
        )
    frame = pd.DataFrame(rows, columns=["icao24", "snapshot_time_s", *FEATURE_COLUMNS])
    # Explicit types: a history with no airborne report gives an empty, untyped frame.
    return frame.astype(
        {"snapshot_time_s": int, "altitude_loss_m": float, "turn_deg": float, "silence_s": int}
    )
