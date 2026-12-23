"""Run the tracker on a real OpenSky recording and score it against the aircraft ids.

The tracker never sees icao24; we use it afterwards as the answer key: a good track follows
one aircraft only (pure), and each aircraft is followed by one track (no breaks).
Run: python notebooks/evaluate_tracker_on_recording.py data/sessions/<session>
"""

import argparse
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from airspace_monitor.ingest.replay import iter_snapshots
from airspace_monitor.ingest.storage import read_session
from airspace_monitor.tracking.reports import snapshot_reports
from airspace_monitor.tracking.tracker import CONFIRM_HITS, Tracker

# ADS-B positions are accurate to tens of metres, but the dead-reckoned ones also carry the
# error of the reported speed and heading times the age: 150 m was the best of 50/150/300.
MEASUREMENT_STD_M = 150.0
# Real aircraft turn and climb near airports: 3 m/s^2 was the best of 1 and 3.
ACCEL_STD_MPS2 = 3.0


@dataclass(frozen=True)
class Score:
    tracks: int
    aircraft: int
    tracks_per_aircraft: float
    mixed_tracks: int
    purity: float


def score_run(session_dir: Path, dead_reckoning: bool) -> Score:
    tracker = Tracker(MEASUREMENT_STD_M, ACCEL_STD_MPS2)
    ids_by_track: dict[int, list[str]] = defaultdict(list)
    for snapshot_time_s, rows in iter_snapshots(read_session(session_dir)):
        reports = snapshot_reports(rows, snapshot_time_s, dead_reckoning=dead_reckoning)
        positions_m = [(r.east_m, r.north_m) for r in reports]
        for report_index, track_id in tracker.step(float(snapshot_time_s), positions_m).items():
            ids_by_track[track_id].append(reports[report_index].icao24)

    # Only tracks that lived long enough to be confirmed count; tentative noise does not.
    real = {t: ids for t, ids in ids_by_track.items() if len(ids) >= CONFIRM_HITS}
    tracks_by_aircraft: dict[str, set[int]] = defaultdict(set)
    for track_id, ids in real.items():
        for icao24 in ids:
            tracks_by_aircraft[icao24].add(track_id)
    majority = sum(Counter(ids).most_common(1)[0][1] for ids in real.values())
    return Score(
        tracks=len(real),
        aircraft=len(tracks_by_aircraft),
        tracks_per_aircraft=sum(map(len, tracks_by_aircraft.values())) / len(tracks_by_aircraft),
        mixed_tracks=sum(1 for ids in real.values() if len(set(ids)) > 1),
        purity=majority / sum(map(len, real.values())),
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Turkish letters in the Windows console
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("session_dir", type=Path)
    args = parser.parse_args()

    without = score_run(args.session_dir, dead_reckoning=False)
    with_dr = score_run(args.session_dir, dead_reckoning=True)
    print("| | Konum zamanı düzeltilmeden | Dead reckoning ile |")
    print("|---|---|---|")
    print(f"| Uçak (icao24) | {without.aircraft} | {with_dr.aircraft} |")
    print(f"| Onaylanmış iz (≥ {CONFIRM_HITS} ölçüm) | {without.tracks} | {with_dr.tracks} |")
    print(
        f"| Uçak başına iz (ideal 1) | {without.tracks_per_aircraft:.2f} "
        f"| {with_dr.tracks_per_aircraft:.2f} |"
    )
    print(f"| İki uçağı karıştıran iz | {without.mixed_tracks} | {with_dr.mixed_tracks} |")
    print(f"| İz saflığı | %{100 * without.purity:.1f} | %{100 * with_dr.purity:.1f} |")


if __name__ == "__main__":
    main()
