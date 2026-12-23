"""Track management: start, confirm and delete tracks around the Kalman filter.

A new report that matches no track starts a *tentative* track. It is *confirmed* after a
few more reports, so a single noisy report never shows up as an aircraft. A track that gets
no reports for too long is deleted.
"""

from dataclasses import dataclass

from airspace_monitor.tracking.association import associate_nearest
from airspace_monitor.tracking.kalman import ConstantVelocityKalman

# 3 reports in a row (the first plus two more, about 20 s at our 10 s polling).
CONFIRM_HITS = 3
# A tentative track that misses one poll was most likely noise: drop it at once.
TENTATIVE_MAX_COAST_S = 15.0
# A confirmed aircraft may go quiet for a while (coverage gap): keep predicting for 60 s.
CONFIRMED_MAX_COAST_S = 60.0


@dataclass
class Track:
    """One aircraft as the tracker sees it."""

    track_id: int
    kf: ConstantVelocityKalman
    time_s: float  # time the filter has been predicted to
    last_update_s: float  # time of the last report that matched
    hits: int = 1
    confirmed: bool = False

    def coast_s(self) -> float:
        """Seconds since the last matching report."""
        return self.time_s - self.last_update_s

    def is_dead(self) -> bool:
        limit_s = CONFIRMED_MAX_COAST_S if self.confirmed else TENTATIVE_MAX_COAST_S
        return self.coast_s() > limit_s


class Tracker:
    """Runs predict, associate, update, start and delete for every new set of reports."""

    def __init__(self, measurement_std_m: float, accel_std_mps2: float) -> None:
        self.measurement_std_m = measurement_std_m
        self.accel_std_mps2 = accel_std_mps2
        self.tracks: list[Track] = []
        self._next_id = 1

    def step(self, time_s: float, reports_m: list[tuple[float, float]]) -> dict[int, int]:
        """Process the reports (east_m, north_m) that arrived at `time_s`.

        Returns which track each report went to: {report index: track id}.
        """
        assigned: dict[int, int] = {}
        # 1. Predict every track to now.
        for track in self.tracks:
            track.kf.predict(time_s - track.time_s)
            track.time_s = time_s

        # 2. Match reports to tracks, 3. update the matched ones.
        result = associate_nearest([t.kf for t in self.tracks], reports_m)
        for track_index, report_index in result.pairs:
            track = self.tracks[track_index]
            track.kf.update(*reports_m[report_index])
            track.last_update_s = time_s
            track.hits += 1
            assigned[report_index] = track.track_id
            if track.hits >= CONFIRM_HITS:
                track.confirmed = True

        # 4. Delete tracks that have been quiet too long.
        self.tracks = [t for t in self.tracks if not t.is_dead()]

        # 5. Every report nobody claimed starts a new tentative track.
        for report_index in result.unmatched_reports:
            east_m, north_m = reports_m[report_index]
            kf = ConstantVelocityKalman(
                east_m, north_m, self.measurement_std_m, self.accel_std_mps2
            )
            self.tracks.append(Track(self._next_id, kf, time_s, time_s))
            assigned[report_index] = self._next_id
            self._next_id += 1
        return assigned

    def confirmed_tracks(self) -> list[Track]:
        return [t for t in self.tracks if t.confirmed]
