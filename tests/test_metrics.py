"""Tests for the tracker error measures."""

import numpy as np
import pytest

from airspace_monitor.tracking.metrics import position_rmse_m


def test_rmse_of_a_perfect_estimate_is_zero() -> None:
    path_m = np.array([[0.0, 0.0], [100.0, 50.0]])

    assert position_rmse_m(path_m, path_m) == 0.0


def test_rmse_averages_squared_distances_over_moments() -> None:
    # Three moments: one 5 m off (a 3-4-5 triangle), two exact. sqrt(25 / 3) = 2.89 m.
    estimated_m = np.array([[3.0, 4.0], [0.0, 0.0], [0.0, 0.0]])

    assert position_rmse_m(estimated_m, np.zeros((3, 2))) == pytest.approx(np.sqrt(25 / 3))


def test_rmse_refuses_arrays_of_different_length() -> None:
    with pytest.raises(ValueError, match="shapes differ"):
        position_rmse_m(np.zeros((3, 2)), np.zeros((2, 2)))
