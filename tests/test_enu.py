"""Tests for converting WGS84 positions to local East-North-Up metres."""

import math

import pytest

from airspace_monitor.geo.enu import (
    EARTH_RADIUS_M,
    WGS84_A_M,
    WGS84_F,
    GeoPoint,
    to_ecef,
    to_enu,
    to_enu_flat,
)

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


def test_ecef_of_equator_at_greenwich_is_on_the_x_axis() -> None:
    assert to_ecef(GeoPoint(0.0, 0.0)) == pytest.approx((WGS84_A_M, 0.0, 0.0))


def test_ecef_of_north_pole_is_21_km_closer_than_the_equator() -> None:
    x_m, y_m, z_m = to_ecef(GeoPoint(90.0, 0.0))

    assert (x_m, y_m) == pytest.approx((0.0, 0.0), abs=1e-6)
    assert z_m == pytest.approx(WGS84_A_M * (1 - WGS84_F))
    assert WGS84_A_M - z_m == pytest.approx(21_385, abs=1)


def test_exact_enu_of_a_point_straight_above_is_pure_up() -> None:
    plane = GeoPoint(39.93, 32.85, 10_900.0)

    assert to_enu(plane, ANKARA) == pytest.approx((0.0, 0.0, 10_000.0), abs=1e-6)


def test_exact_and_flat_agree_close_to_the_origin() -> None:
    # About 1 km north-east of Ankara: the Earth's curve does not show yet. What is left is
    # the sphere's single radius against the ellipsoid's two: under 0.5 %, about 2 m here.
    nearby = GeoPoint(39.937, 32.859, 900.0)

    exact_east_m, exact_north_m, exact_up_m = to_enu(nearby, ANKARA)
    flat_east_m, flat_north_m, _ = to_enu_flat(nearby, ANKARA)

    assert exact_east_m == pytest.approx(flat_east_m, rel=0.005)
    assert exact_north_m == pytest.approx(flat_north_m, rel=0.005)
    assert exact_up_m == pytest.approx(0.0, abs=0.5)


def test_ground_falls_away_below_the_flat_map() -> None:
    # 85.6 km east on the ground: the curve drops it about d^2 / 2R = 575 m below the map.
    ground = GeoPoint(39.93, 33.85, 900.0)

    _, _, up_m = to_enu(ground, ANKARA)

    assert up_m == pytest.approx(-575, abs=5)
