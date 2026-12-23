"""Convert WGS84 positions (degrees) to a local East-North-Up frame (metres).

The tracker works in metres: new position = old position + velocity x time only makes sense
when position and velocity share a unit. A degree of longitude is not a fixed distance
(about 111 km at the equator, 85 km over Ankara, 0 at the poles), so degrees will not do.
"""

import math
from dataclasses import dataclass

# Mean Earth radius. A sphere is accurate enough for a local flat map; the exact WGS84
# ellipsoid version comes next, and a test will measure how far apart the two are.
EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True)
class GeoPoint:
    """A WGS84 position."""

    latitude_deg: float
    longitude_deg: float
    altitude_m: float = 0.0


def to_enu_flat(point: GeoPoint, origin: GeoPoint) -> tuple[float, float, float]:
    """East, north and up of `point` in metres, seen from `origin`.

    Flat-Earth approximation: good near the origin, worse the farther away the point is.
    """
    d_lat_rad = math.radians(point.latitude_deg - origin.latitude_deg)
    d_lon_rad = math.radians(point.longitude_deg - origin.longitude_deg)
    east_m = EARTH_RADIUS_M * d_lon_rad * math.cos(math.radians(origin.latitude_deg))
    north_m = EARTH_RADIUS_M * d_lat_rad
    up_m = point.altitude_m - origin.altitude_m
    return east_m, north_m, up_m
