"""Data model for one OpenSky state vector (one aircraft at one moment)."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StateVector:
    """One aircraft report from OpenSky /states/all. Fields that OpenSky may omit are None."""

    icao24: str
    callsign: str | None
    origin_country: str
    time_position_s: int | None
    last_contact_s: int
    longitude_deg: float | None
    latitude_deg: float | None
    baro_altitude_m: float | None
    on_ground: bool
    velocity_mps: float | None
    true_track_deg: float | None
    vertical_rate_mps: float | None
    geo_altitude_m: float | None
    squawk: str | None
    position_source: int


def parse_state(row: list[Any]) -> StateVector:
    """Convert one raw /states/all row (a list, see the OpenSky docs for the order)."""
    callsign = row[1].strip() if row[1] else None
    return StateVector(
        icao24=row[0],
        callsign=callsign or None,
        origin_country=row[2],
        time_position_s=row[3],
        last_contact_s=row[4],
        longitude_deg=row[5],
        latitude_deg=row[6],
        baro_altitude_m=row[7],
        on_ground=row[8],
        velocity_mps=row[9],
        true_track_deg=row[10],
        vertical_rate_mps=row[11],
        geo_altitude_m=row[13],
        squawk=row[14],
        position_source=row[16],
    )
