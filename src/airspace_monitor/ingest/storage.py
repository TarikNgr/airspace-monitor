"""Store OpenSky snapshots as Parquet part files and read them back."""

from dataclasses import asdict
from pathlib import Path

import pandas as pd

from airspace_monitor.ingest.models import StateVector

# Explicit column types, so every part file has the same schema even when a column is empty.
# The capitalised types (Int64, Float64, boolean, string) allow missing values (pd.NA).
SCHEMA = {
    "snapshot_time_s": "int64",
    "icao24": "string",
    "callsign": "string",
    "origin_country": "string",
    "time_position_s": "Int64",
    "last_contact_s": "int64",
    "longitude_deg": "Float64",
    "latitude_deg": "Float64",
    "baro_altitude_m": "Float64",
    "on_ground": "boolean",
    "velocity_mps": "Float64",
    "true_track_deg": "Float64",
    "vertical_rate_mps": "Float64",
    "geo_altitude_m": "Float64",
    "squawk": "string",
    "position_source": "int64",
}
PART_GLOB = "part-*.parquet"


def states_to_frame(states: list[StateVector], snapshot_time_s: int) -> pd.DataFrame:
    """Turn one snapshot into a table: one row per aircraft, tagged with the snapshot time."""
    rows = [{"snapshot_time_s": snapshot_time_s, **asdict(state)} for state in states]
    return pd.DataFrame(rows, columns=list(SCHEMA)).astype(SCHEMA)


def write_part(frame: pd.DataFrame, session_dir: Path, part_index: int) -> Path:
    """Write one part file. It appears under its final name only once it is complete."""
    session_dir.mkdir(parents=True, exist_ok=True)
    path = session_dir / f"part-{part_index:04d}.parquet"
    tmp_path = path.with_name(path.name + ".tmp")
    frame.to_parquet(tmp_path, index=False)
    tmp_path.replace(path)
    return path


def read_session(session_dir: Path) -> pd.DataFrame:
    """Read every part file of a recording session into one table, in recording order."""
    parts = sorted(session_dir.glob(PART_GLOB))
    if not parts:
        raise FileNotFoundError(f"no {PART_GLOB} files in {session_dir}")
    return pd.concat([pd.read_parquet(part) for part in parts], ignore_index=True)
