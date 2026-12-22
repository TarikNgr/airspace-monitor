"""Replay a recorded session snapshot by snapshot, in real time or faster.

Run: python -m airspace_monitor.ingest.replay data/sessions/<session> --speed 60
"""

import argparse
import logging
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from airspace_monitor.ingest.storage import read_session

logger = logging.getLogger(__name__)

# Receives (snapshot_time_s, rows of that snapshot). Phase 2 will plug the map in here.
SnapshotHandler = Callable[[int, pd.DataFrame], None]


def iter_snapshots(frame: pd.DataFrame) -> Iterator[tuple[int, pd.DataFrame]]:
    """Yield (snapshot_time_s, rows of that snapshot) in time order, one row per aircraft.

    Recordings made before the recorder skipped repeated snapshots can hold an aircraft
    twice in the same snapshot; the last copy is kept.
    """
    for snapshot_time_s, rows in frame.groupby("snapshot_time_s", sort=True):
        unique_rows = rows.drop_duplicates(subset="icao24", keep="last")
        yield int(snapshot_time_s), unique_rows.reset_index(drop=True)


def replay(
    frame: pd.DataFrame,
    handler: SnapshotHandler,
    speed: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Pass each snapshot to `handler`, waiting the recorded gap divided by `speed`.

    speed=1 is real time, speed=60 plays one recorded minute per second, speed=0 does
    not wait at all. Returns the number of snapshots replayed.
    """
    if speed < 0:
        raise ValueError(f"speed must be >= 0, got {speed}")
    previous_s: int | None = None
    count = 0
    for snapshot_time_s, rows in iter_snapshots(frame):
        if previous_s is not None and speed > 0:
            sleep((snapshot_time_s - previous_s) / speed)
        handler(snapshot_time_s, rows)
        previous_s = snapshot_time_s
        count += 1
    return count


def log_snapshot(snapshot_time_s: int, rows: pd.DataFrame) -> None:
    """Default handler: one log line per snapshot."""
    airborne = int((~rows["on_ground"]).sum())
    clock_utc = datetime.fromtimestamp(snapshot_time_s, UTC).strftime("%H:%M:%S")
    logger.info("%s UTC: %d aircraft, %d airborne", clock_utc, len(rows), airborne)


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Replay a recorded OpenSky session.")
    parser.add_argument("session_dir", type=Path, help="e.g. data/sessions/20261222T181800Z")
    parser.add_argument("--speed", type=float, default=1.0, help="1 = real time, 0 = no wait")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    frame = read_session(args.session_dir)
    logger.info(
        "Loaded %d rows, %d snapshots, %d aircraft",
        len(frame), frame["snapshot_time_s"].nunique(), frame["icao24"].nunique(),
    )  # fmt: skip
    count = replay(frame, log_snapshot, speed=args.speed)
    logger.info("Replayed %d snapshots", count)


if __name__ == "__main__":
    main()
