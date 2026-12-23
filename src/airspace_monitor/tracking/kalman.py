"""Constant-velocity Kalman filter, written from scratch with numpy.

State vector x = [east_m, north_m, vel_east_mps, vel_north_mps] in the local ENU frame
(ADR 0001). Measurements are positions only: z = [east_m, north_m].
"""

import numpy as np
from numpy.typing import NDArray

Matrix = NDArray[np.float64]

# H picks the measured part (the position) out of the state: z = H @ x.
MEASUREMENT_MATRIX: Matrix = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
    ]
)


def transition_matrix(dt_s: float) -> Matrix:
    """F: moves a state dt_s seconds ahead at constant velocity (fly_straight as a matrix)."""
    return np.array(
        [
            [1.0, 0.0, dt_s, 0.0],
            [0.0, 1.0, 0.0, dt_s],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def process_noise(dt_s: float, accel_std_mps2: float) -> Matrix:
    """Q: how much the state can drift in dt_s because of accelerations the model ignores.

    An unknown acceleration a, held for dt_s, moves the position by a*dt^2/2 and the velocity
    by a*dt. Q is the covariance of those moves, for an acceleration of `accel_std_mps2`.
    """
    pos_var = dt_s**4 / 4
    pos_vel_cov = dt_s**3 / 2
    vel_var = dt_s**2
    return accel_std_mps2**2 * np.array(
        [
            [pos_var, 0.0, pos_vel_cov, 0.0],
            [0.0, pos_var, 0.0, pos_vel_cov],
            [pos_vel_cov, 0.0, vel_var, 0.0],
            [0.0, pos_vel_cov, 0.0, vel_var],
        ]
    )


# Before the second report we know nothing about the velocity: allow airliner speeds,
# up to about 300 m/s (1080 km/h), as one standard deviation.
INITIAL_SPEED_STD_MPS = 300.0


class ConstantVelocityKalman:
    """Tracks one aircraft. Keeps the state estimate x and its uncertainty P.

    x and P are the usual names in every Kalman text; they are kept here on purpose.
    """

    def __init__(
        self,
        east_m: float,
        north_m: float,
        measurement_std_m: float,
        accel_std_mps2: float,
    ) -> None:
        """Start a track at the first reported position, with an unknown velocity."""
        self.x: Matrix = np.array([east_m, north_m, 0.0, 0.0])
        self.P: Matrix = np.diag(
            [
                measurement_std_m**2,
                measurement_std_m**2,
                INITIAL_SPEED_STD_MPS**2,
                INITIAL_SPEED_STD_MPS**2,
            ]
        )
        self.R: Matrix = np.eye(2) * measurement_std_m**2
        self.accel_std_mps2 = accel_std_mps2

    def predict(self, dt_s: float) -> None:
        """Move the estimate dt_s seconds ahead. The uncertainty grows."""
        F = transition_matrix(dt_s)
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + process_noise(dt_s, self.accel_std_mps2)

    def update(self, east_m: float, north_m: float) -> None:
        """Blend in a measured position. The uncertainty shrinks."""
        z = np.array([east_m, north_m])
        H = MEASUREMENT_MATRIX
        innovation = z - H @ self.x  # measured minus predicted position
        S = H @ self.P @ H.T + self.R  # uncertainty of that difference
        K = self.P @ H.T @ np.linalg.inv(S)  # Kalman gain: how much to trust the measurement
        self.x = self.x + K @ innovation
        self.P = (np.eye(4) - K @ H) @ self.P

    def mahalanobis_sq(self, east_m: float, north_m: float) -> float:
        """Squared distance of a report from the predicted position, in units of uncertainty.

        A report that truly belongs to this track scores about 2 on average (chi-square, 2 DOF).
        """
        H = MEASUREMENT_MATRIX
        innovation = np.array([east_m, north_m]) - H @ self.x
        S = H @ self.P @ H.T + self.R
        return float(innovation @ np.linalg.solve(S, innovation))
