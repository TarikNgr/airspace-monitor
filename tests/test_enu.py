"""Tests for converting WGS84 positions to local East-North-Up metres."""

import math

import pytest

from airspace_monitor.geo.enu import EARTH_RADIUS_M, GeoPoint, to_enu_flat

ANKARA = GeoPoint(latitude_deg=39.93, longitude_deg=32.85, altitude_m=900.0)
# One degree along a meridian, on our spherical Earth: R x pi/180, about 111 195 m.
ONE_DEGREE_M = EARTH_RADIUS_M * math.pi / 180


def test_origin_is_zero() -> None:
    assert to_enu_flat(ANKARA, ANKARA) == (0.0, 0.0, 0.0)


def test_one_degree_north_is_one_meridian_degree() -> None:
    north = GeoPoint(40.93, 32.85, 900.0)

    east_m, north_m, up_m = to_enu_flat(north, ANKARA)

    assert east_m == 0.0
    assert north_m == pytest.approx(ONE_DEGREE_M)
    assert up_m == 0.0


def test_one_degree_east_shrinks_with_latitude() -> None:
    east = GeoPoint(39.93, 33.85, 900.0)

    east_m, _, _ = to_enu_flat(east, ANKARA)

    # About 85.3 km over Ankara instead of 111.2 km at the equator.
    assert east_m == pytest.approx(ONE_DEGREE_M * math.cos(math.radians(39.93)))
    assert east_m == pytest.approx(85_267, abs=1)


def test_west_is_negative_east() -> None:
    east = GeoPoint(39.93, 33.85, 900.0)
    west = GeoPoint(39.93, 31.85, 900.0)

    assert to_enu_flat(west, ANKARA)[0] == pytest.approx(-to_enu_flat(east, ANKARA)[0])


def test_up_is_altitude_above_origin() -> None:
    plane = GeoPoint(39.93, 32.85, 10_900.0)

    assert to_enu_flat(plane, ANKARA)[2] == 10_000.0
