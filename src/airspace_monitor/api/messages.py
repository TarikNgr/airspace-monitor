"""Turn recorded snapshots into JSON messages for the map."""

from typing import Any

import pandas as pd

# Columns the map needs, and the shorter names the browser receives them under.
MAP_FIELDS = {
    "icao24": "icao24",
    "callsign": "callsign",
    "latitude_deg": "lat_deg",
    "longitude_deg": "lon_deg",
    "baro_altitude_m": "altitude_m",
    "true_track_deg": "heading_deg",
    "velocity_mps": "velocity_mps",
    "on_ground": "on_ground",
}


def snapshot_to_message(snapshot_time_s: int, rows: pd.DataFrame) -> dict[str, Any]:
    """Build the WebSocket message for one snapshot. Aircraft without a position are left out."""
    with_position = rows.dropna(subset=["latitude_deg", "longitude_deg"])
    table = with_position[list(MAP_FIELDS)].rename(columns=MAP_FIELDS)
    # Missing values are pd.NA in pandas; JSON has no such value, so turn them into None (null).
    aircraft = table.astype(object).where(table.notna(), None).to_dict(orient="records")
    return {"type": "snapshot", "time_s": snapshot_time_s, "aircraft": aircraft}
