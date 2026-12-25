"""A synthetic demo recording: 15 minutes of made-up traffic over Turkey, in the recorder's format.

OpenSky's terms (section 3 iii) forbid sharing recorded data, so the repository and the
Docker image ship this instead. Every aircraft is invented: icao24 "sim001" can never be a
real aircraft, because a real icao24 has six hexadecimal digits and "s" is not one.

Four aircraft carry the Phase 4 injections (squawk 7700, dive, circling, silence), so the
anomaly rules have something to find.

Make the files:  python -m airspace_monitor.sim.demo data/sample/demo
"""

import argparse
import math
import random
from pathlib import Path

import pandas as pd

from airspace_monitor.anomaly.inject import (
    inject_circling,
    inject_dive,
    inject_silence,
    inject_squawk,
)
from airspace_monitor.anomaly.rules import KM_PER_DEG_LAT, AnomalyEvent
from airspace_monitor.ingest.opensky import TURKEY_BBOX
from airspace_monitor.ingest.storage import SCHEMA, write_part
from airspace_monitor.sim.trajectory import State, fly_straight

SEED = 2026
# 2026-01-01 12:00:00 UTC: a fixed clock, so every run writes the same files.
START_TIME_S = 1_767_268_800
DURATION_S = 15 * 60
REPORT_INTERVAL_S = 10
# Same split as the recorder: one part file per 5 minutes.
PART_DURATION_S = 5 * 60
N_ORDINARY = 36
# Airliner cruise: 210-250 m/s at 9-12 km. Climbs and descents are ordinary, not anomalies.
CRUISE_SPEED_MPS = (210.0, 250.0)
CRUISE_ALTITUDE_M = (9_000.0, 12_000.0)
CLIMB_RATE_MPS = 8.0
DESCENT_RATE_MPS = -6.0
# Anomalies start 5 minutes in: the rules need a few minutes of ordinary flight before.
ANOMALY_START_S = START_TIME_S + 5 * 60
DIVE_RATE_MPS = 30.0
DIVE_DURATION_S = 120
SILENCE_S = 180
# Anomalous flights start in central Anatolia and fly east, so they stay > 50 km inside the
# box for the whole session: (latitude, longitude, heading). Ankara, Konya, Kayseri, Sivas.
ANOMALY_STARTS = {
    "squawk": (39.9, 32.8, 80.0),
    "dive": (37.9, 32.5, 60.0),
    "circling": (38.7, 35.5, 100.0),
    "silence": (39.75, 37.0, 90.0),
}


def flight(
    icao24: str,
    latitude_deg: float,
    longitude_deg: float,
    heading_deg: float,
    speed_mps: float,
    altitude_m: float,
    vertical_rate_mps: float,
    squawk: str,
) -> pd.DataFrame:
    """One aircraft flying a straight line for the whole session, a report every interval."""
    heading_rad = math.radians(heading_deg)
    start = State(
        time_s=START_TIME_S,
        east_m=0.0,
        north_m=0.0,
        vel_east_mps=speed_mps * math.sin(heading_rad),
        vel_north_mps=speed_mps * math.cos(heading_rad),
    )
    # The last report is one interval before the end, so 15 minutes fill exactly 3 part files.
    states = [start, *fly_straight(start, DURATION_S - REPORT_INTERVAL_S, REPORT_INTERVAL_S)]
    # A few hundred km from the start point: a flat-Earth step is close enough for a demo map.
    m_per_deg_lat = KM_PER_DEG_LAT * 1000
    m_per_deg_lon = m_per_deg_lat * math.cos(math.radians(latitude_deg))
    rows = []
    for state in states:
        time_s = int(state.time_s)
        rows.append(
            {
                "snapshot_time_s": time_s,
                "icao24": icao24,
                "callsign": icao24.upper(),
                "origin_country": "Simulation",
                "time_position_s": time_s,
                "last_contact_s": time_s,
                "longitude_deg": longitude_deg + state.east_m / m_per_deg_lon,
                "latitude_deg": latitude_deg + state.north_m / m_per_deg_lat,
                "baro_altitude_m": altitude_m + vertical_rate_mps * (time_s - START_TIME_S),
                "on_ground": False,
                "velocity_mps": speed_mps,
                "true_track_deg": heading_deg % 360,
                "vertical_rate_mps": vertical_rate_mps,
                "geo_altitude_m": None,
                "squawk": squawk,
                "position_source": 0,
            }
        )
    return pd.DataFrame(rows, columns=list(SCHEMA)).astype(SCHEMA)


def inside_box(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep only reports inside the Turkey box, as OpenSky's bounding-box query would."""
    latitude = frame["latitude_deg"]
    longitude = frame["longitude_deg"]
    inside = latitude.between(TURKEY_BBOX["lamin"], TURKEY_BBOX["lamax"]) & longitude.between(
        TURKEY_BBOX["lomin"], TURKEY_BBOX["lomax"]
    )
    return frame[inside]


def random_squawk(rng: random.Random) -> str:
    """An ordinary transponder code: four octal digits starting with 2, never an emergency."""
    return "2" + "".join(str(rng.randrange(8)) for _ in range(3))


def demo_session(seed: int = SEED) -> tuple[pd.DataFrame, list[AnomalyEvent]]:
    """The whole demo recording, and the anomalies injected into it (the answer key)."""
    rng = random.Random(seed)
    flights: list[pd.DataFrame] = []
    for number in range(1, N_ORDINARY + 1):
        cruise_m = rng.uniform(*CRUISE_ALTITUDE_M)
        # Most aircraft cruise level; some climb out of an airport, some descend into one.
        profile = rng.choice(["level"] * 4 + ["climb", "descent"])
        if profile == "climb":
            altitude_m, vertical_rate_mps = cruise_m - 7_000.0, CLIMB_RATE_MPS
        elif profile == "descent":
            altitude_m, vertical_rate_mps = cruise_m, DESCENT_RATE_MPS
        else:
            altitude_m, vertical_rate_mps = cruise_m, 0.0
        flights.append(
            flight(
                f"sim{number:03d}",
                latitude_deg=rng.uniform(TURKEY_BBOX["lamin"] + 0.5, TURKEY_BBOX["lamax"] - 0.5),
                longitude_deg=rng.uniform(TURKEY_BBOX["lomin"] + 0.5, TURKEY_BBOX["lomax"] - 0.5),
                heading_deg=rng.uniform(0.0, 360.0),
                speed_mps=rng.uniform(*CRUISE_SPEED_MPS),
                altitude_m=altitude_m,
                vertical_rate_mps=vertical_rate_mps,
                squawk=random_squawk(rng),
            )
        )

    truth: list[AnomalyEvent] = []
    for number, (kind, (latitude_deg, longitude_deg, heading_deg)) in enumerate(
        ANOMALY_STARTS.items(), start=N_ORDINARY + 1
    ):
        history = flight(
            f"sim{number:03d}",
            latitude_deg,
            longitude_deg,
            heading_deg,
            speed_mps=230.0,
            altitude_m=11_000.0,
            vertical_rate_mps=0.0,
            squawk=random_squawk(rng),
        )
        if kind == "squawk":
            history, event = inject_squawk(history, ANOMALY_START_S, "7700")
        elif kind == "dive":
            history, event = inject_dive(history, ANOMALY_START_S, DIVE_RATE_MPS, DIVE_DURATION_S)
        elif kind == "circling":
            history, event = inject_circling(history, ANOMALY_START_S)
        else:
            history, event = inject_silence(history, ANOMALY_START_S, SILENCE_S)
        flights.append(history)
        truth.append(event)

    frame = inside_box(pd.concat(flights, ignore_index=True))
    frame = frame.sort_values(["snapshot_time_s", "icao24"], ignore_index=True)
    return frame, truth


def write_demo_session(session_dir: Path, seed: int = SEED) -> list[Path]:
    """Write the demo recording as part files, one per PART_DURATION_S, like the recorder."""
    frame, _ = demo_session(seed)
    part_of_row = (frame["snapshot_time_s"] - START_TIME_S) // PART_DURATION_S
    return [
        write_part(part.reset_index(drop=True), session_dir, int(index) + 1)
        for index, part in frame.groupby(part_of_row)
    ]


def main() -> None:
    """Command-line entry point: write the demo recording into a folder."""
    parser = argparse.ArgumentParser(description="Write the synthetic demo recording.")
    parser.add_argument("session_dir", type=Path, help="e.g. data/sample/demo")
    args = parser.parse_args()
    for path in write_demo_session(args.session_dir):
        print(path)


if __name__ == "__main__":
    main()
