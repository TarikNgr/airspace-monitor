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


# WGS84 ellipsoid: the Earth is slightly flattened, 21 km less from centre to pole than to
# the equator. These two numbers define it; everything else is derived from them.
WGS84_A_M = 6_378_137.0  # equatorial radius
WGS84_F = 1 / 298.257223563  # flattening
WGS84_E2 = WGS84_F * (2 - WGS84_F)  # eccentricity squared


def to_ecef(point: GeoPoint) -> tuple[float, float, float]:
    """Earth-Centred Earth-Fixed x, y, z of `point` in metres.

    x points to latitude 0 / longitude 0, y to longitude 90 E, z to the North Pole.
    """
    lat_rad = math.radians(point.latitude_deg)
    lon_rad = math.radians(point.longitude_deg)
    # Distance from the surface to the polar axis along the normal; grows towards the poles.
    n_m = WGS84_A_M / math.sqrt(1 - WGS84_E2 * math.sin(lat_rad) ** 2)
    x_m = (n_m + point.altitude_m) * math.cos(lat_rad) * math.cos(lon_rad)
    y_m = (n_m + point.altitude_m) * math.cos(lat_rad) * math.sin(lon_rad)
    z_m = (n_m * (1 - WGS84_E2) + point.altitude_m) * math.sin(lat_rad)
    return x_m, y_m, z_m


def to_enu(point: GeoPoint, origin: GeoPoint) -> tuple[float, float, float]:
    """East, north and up of `point` in metres, seen from `origin`, on the WGS84 ellipsoid.

    Exact: both points go to ECEF, then the difference is turned to face east/north/up.
    """
    x_m, y_m, z_m = to_ecef(point)
    x0_m, y0_m, z0_m = to_ecef(origin)
    dx_m, dy_m, dz_m = x_m - x0_m, y_m - y0_m, z_m - z0_m

    lat0_rad = math.radians(origin.latitude_deg)
    lon0_rad = math.radians(origin.longitude_deg)
    sin_lat, cos_lat = math.sin(lat0_rad), math.cos(lat0_rad)
    sin_lon, cos_lon = math.sin(lon0_rad), math.cos(lon0_rad)

    # Each axis is a dot product with that direction's unit vector at the origin (in ECEF).
    east_m = -sin_lon * dx_m + cos_lon * dy_m
    north_m = -sin_lat * cos_lon * dx_m - sin_lat * sin_lon * dy_m + cos_lat * dz_m
    up_m = cos_lat * cos_lon * dx_m + cos_lat * sin_lon * dy_m + sin_lat * dz_m
    return east_m, north_m, up_m
