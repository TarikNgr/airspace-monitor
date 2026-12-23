"""Record OpenSky snapshots of Turkish airspace to Parquet part files.

Run: python -m airspace_monitor.ingest.record --minutes 60
"""

import argparse
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
import pandas as pd

from airspace_monitor.ingest.auth import TokenProvider, load_credentials
from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.opensky import TURKEY_BBOX, CreditsExhaustedError, OpenSkyClient
from airspace_monitor.ingest.storage import states_to_frame, write_part
from airspace_monitor.ingest.validation import split_valid

logger = logging.getLogger(__name__)

# 10 s between queries: 360 queries x 3 credits = 1080 credits per hour (daily quota: 4000).
POLL_INTERVAL_S = 10.0
# Write buffered snapshots to disk every 30 polls (5 min): a crash loses at most that much.
SNAPSHOTS_PER_PART = 30
REQUEST_TIMEOUT_S = 10.0
SESSIONS_DIR = Path("data") / "sessions"


class StatesSource(Protocol):
    """Anything with get_states(), e.g. OpenSkyClient, or a fake one in tests."""

    def get_states(self, bbox: dict[str, float]) -> dict[str, Any]: ...


def record_session(
    source: StatesSource,
    bbox: dict[str, float],
    session_dir: Path,
    duration_s: float,
    poll_interval_s: float = POLL_INTERVAL_S,
    snapshots_per_part: int = SNAPSHOTS_PER_PART,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    on_snapshot: Callable[[int, pd.DataFrame], None] | None = None,
    stop: threading.Event | None = None,
) -> int:
    """Poll `source` every `poll_interval_s` until `duration_s` has passed.

    Snapshots are buffered and written as Parquet part files. Whatever is buffered is
    written even when the loop stops early (credits used up, Ctrl+C, network failure).
    OpenSky sometimes answers two polls with the same snapshot; the repeat is skipped.
    `on_snapshot` is called with each new snapshot (the live map uses it). Setting `stop`
    ends the loop after the current poll. Returns the number of snapshots recorded.
    """
    buffer: list[pd.DataFrame] = []
    part_index = 0
    snapshots = 0
    last_snapshot_time_s: int | None = None

    def flush() -> None:
        nonlocal part_index
        if buffer:
            part_index += 1
            path = write_part(pd.concat(buffer, ignore_index=True), session_dir, part_index)
            logger.info("Wrote %s (%d snapshots)", path.name, len(buffer))
            buffer.clear()

    start_s = clock()
    try:
        while clock() - start_s < duration_s and not (stop is not None and stop.is_set()):
            poll_start_s = clock()
            data = source.get_states(bbox)
            if data["time"] == last_snapshot_time_s:
                logger.info("Same snapshot as the previous poll (time %d); skipped", data["time"])
            else:
                last_snapshot_time_s = data["time"]
                states = [parse_state(row) for row in data["states"] or []]
                valid, rejected = split_valid(states, now_s=data["time"])
                snapshots += 1
                logger.info(
                    "Snapshot %d: %d aircraft, %d valid, rejected %s",
                    snapshots, len(states), len(valid), dict(rejected),
                )  # fmt: skip
                frame = states_to_frame(states, snapshot_time_s=data["time"])
                buffer.append(frame)
                if on_snapshot is not None:
                    on_snapshot(data["time"], frame)
                if len(buffer) >= snapshots_per_part:
                    flush()
            # Subtract the time the request took, so polls stay poll_interval_s apart.
            sleep(max(0.0, poll_interval_s - (clock() - poll_start_s)))
    except CreditsExhaustedError as error:
        logger.error("Stopping early: %s", error)
    except KeyboardInterrupt:
        logger.info("Stopped by user (Ctrl+C)")
    finally:
        flush()
    return snapshots


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Record OpenSky snapshots over Turkey.")
    parser.add_argument("--minutes", type=float, default=60.0, help="how long to record")
    parser.add_argument("--credentials", type=Path, default=Path("credentials.json"))
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request is too noisy

    session_dir = SESSIONS_DIR / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logger.info("Recording %.0f min to %s", args.minutes, session_dir)
    with httpx.Client(timeout=REQUEST_TIMEOUT_S) as http:
        client = OpenSkyClient(TokenProvider(load_credentials(args.credentials), http), http)
        count = record_session(client, TURKEY_BBOX, session_dir, duration_s=args.minutes * 60)
    logger.info("Done: %d snapshots in %s", count, session_dir)


if __name__ == "__main__":
    main()
