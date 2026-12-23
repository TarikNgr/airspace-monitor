"""Data association: which new report belongs to which track."""

from dataclasses import dataclass

from airspace_monitor.tracking.kalman import ConstantVelocityKalman

# 99 % of the reports that truly belong to a track score below this (chi-square, 2 DOF).
GATE_MAHALANOBIS_SQ = 9.21


@dataclass(frozen=True)
class Association:
    """One round of matching: (track, report) index pairs, and what was left over."""

    pairs: list[tuple[int, int]]
    unmatched_tracks: list[int]
    unmatched_reports: list[int]


def associate_nearest(
    tracks: list[ConstantVelocityKalman],
    reports_m: list[tuple[float, float]],
    gate_sq: float = GATE_MAHALANOBIS_SQ,
) -> Association:
    """Greedy nearest neighbour: the closest gated pair first; each track and report once.

    `reports_m` are (east_m, north_m) positions. Tracks must already be predicted to the
    reports' time.
    """
    candidates: list[tuple[float, int, int]] = []
    for track_index, track in enumerate(tracks):
        for report_index, (east_m, north_m) in enumerate(reports_m):
            distance_sq = track.mahalanobis_sq(east_m, north_m)
            if distance_sq <= gate_sq:
                candidates.append((distance_sq, track_index, report_index))
    candidates.sort()  # closest pairs first

    used_tracks: set[int] = set()
    used_reports: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, track_index, report_index in candidates:
        if track_index not in used_tracks and report_index not in used_reports:
            pairs.append((track_index, report_index))
            used_tracks.add(track_index)
            used_reports.add(report_index)

    return Association(
        pairs=pairs,
        unmatched_tracks=[i for i in range(len(tracks)) if i not in used_tracks],
        unmatched_reports=[i for i in range(len(reports_m)) if i not in used_reports],
    )
