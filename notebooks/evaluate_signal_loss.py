"""Signal loss rule with and without the coverage map, on the 1-hour recording.

The map is learned from the first half of the recording and judged on the second half,
so the alarms it hides are ones it has never seen.

Run: python notebooks/evaluate_signal_loss.py [session_dir]
"""

import sys
from pathlib import Path

import pandas as pd

from airspace_monitor.anomaly.coverage import COVERAGE_CELL_DEG, cell_of, learn_blind_cells
from airspace_monitor.anomaly.rules import (
    MIN_SILENCE_ALTITUDE_M,
    AnomalyEvent,
    signal_loss_events,
)
from airspace_monitor.ingest.storage import read_session

DEFAULT_SESSION = Path("data/sessions/20261222T181800Z")
TRAIN_FRACTION = 0.5


def silences(
    recording: pd.DataFrame, end_time_s: int, blind: frozenset = frozenset()
) -> list[AnomalyEvent]:
    return [
        event
        for _, history in recording.groupby("icao24")
        for event in signal_loss_events(history, end_time_s, blind)
    ]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    session = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SESSION
    recording = (
        read_session(session)
        .drop_duplicates(["snapshot_time_s", "icao24"])
        .sort_values(["icao24", "snapshot_time_s"])
    )
    start_s = int(recording["snapshot_time_s"].min())
    end_s = int(recording["snapshot_time_s"].max())
    split_s = start_s + int((end_s - start_s) * TRAIN_FRACTION)
    train = recording[recording["snapshot_time_s"] < split_s]
    test = recording[recording["snapshot_time_s"] >= split_s]

    # Where did the training silences start? Each event is the aircraft's last contact.
    by_contact = train.set_index(["icao24", "snapshot_time_s"])
    positions = [
        tuple(by_contact.loc[(e.icao24, e.time_s), ["latitude_deg", "longitude_deg"]])
        for e in silences(train, split_s - 1)
    ]
    blind = learn_blind_cells(positions)

    events = silences(test, end_s, blind)
    high = sum(e.priority == "high" for e in events)
    airborne_high = test[(~test["on_ground"]) & (test["baro_altitude_m"] >= MIN_SILENCE_ALTITUDE_M)]
    hidden = sum(
        cell_of(lat, lon) in blind
        for lat, lon in zip(
            airborne_high["latitude_deg"], airborne_high["longitude_deg"], strict=True
        )
    ) / len(airborne_high)

    minutes = (end_s - split_s) / 60
    print(f"Cell size {COVERAGE_CELL_DEG} deg, map learned from {len(positions)} silences")
    print(f"Blind cells: {len(blind)}")
    print(f"Test half ({minutes:.0f} min): {len(events)} signal loss events")
    print(f"  high priority (operator alarm): {high}")
    print(f"  low priority (known blind cell): {len(events) - high}")
    print(f"High-altitude reports inside blind cells: {hidden:.0%}")


if __name__ == "__main__":
    main()
