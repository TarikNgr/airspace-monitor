"""How good is a tracker? Error measures against a known ground truth."""

import numpy as np

from airspace_monitor.tracking.kalman import Matrix


def position_rmse_m(estimated_m: Matrix, true_m: Matrix) -> float:
    """Root mean square position error in metres.

    Both arrays have one row per moment and two columns: east and north.
    """
    if estimated_m.shape != true_m.shape:
        raise ValueError(f"shapes differ: {estimated_m.shape} vs {true_m.shape}")
    errors_m = estimated_m - true_m
    squared_distances_m2 = np.sum(errors_m**2, axis=1)  # east^2 + north^2, one per row
    return float(np.sqrt(np.mean(squared_distances_m2)))
