"""Turn one recorded OpenSky snapshot into tracker reports in the local ENU frame."""

import math
from dataclasses import dataclass

import pandas as pd

from airspace_monitor.geo.enu import GeoPoint, to_enu
from airspace_monitor.ingest.validation import MAX_POSITION_AGE_S

# Centre of the Turkey query box: the origin of the tracking frame (ADR 0001).
TURKEY_ORIGIN = GeoPoint(latitude_deg=39.0, longitude_deg=35.5)


@dataclass(frozen=True)
class Report:
    """One aircraft position for the tracker. icao24 is kept only to score the tracker."""

    icao24: str
    east_m: float
    north_m: float


def snapshot_reports(
    rows: pd.DataFrame,
    snapshot_time_s: int,
    origin: GeoPoint = TURKEY_ORIGIN,
    dead_reckoning: bool = True,
) -> list[Report]:
    """Airborne aircraft with a fresh position, each moved forward to `snapshot_time_s`.

    OpenSky positions are up to MAX_POSITION_AGE_S old and every aircraft has its own age.
    The tracker predicts all tracks to one time, so each position is pushed forward along
    the aircraft's own reported velocity by its age (dead reckoning). Turn it off only to
    measure what it is worth.
    """
    age_s = snapshot_time_s - rows["time_position_s"]
    fresh = rows[
        rows["latitude_deg"].notna()
        & rows["time_position_s"].notna()
        & ~rows["on_ground"].fillna(False).astype(bool)
        & (age_s <= MAX_POSITION_AGE_S).fillna(False)
    ]
    reports: list[Report] = []
    for row in fresh.itertuples():
        east_m, north_m, _ = to_enu(GeoPoint(row.latitude_deg, row.longitude_deg), origin)
        has_velocity = not pd.isna(row.velocity_mps) and not pd.isna(row.true_track_deg)
        if dead_reckoning and has_velocity:
            # true_track is clockwise from north: east is the sine part, north the cosine.
            heading_rad = math.radians(row.true_track_deg)
            age = snapshot_time_s - row.time_position_s
            east_m += row.velocity_mps * math.sin(heading_rad) * age
            north_m += row.velocity_mps * math.cos(heading_rad) * age
        reports.append(Report(row.icao24, east_m, north_m))
    return reports
