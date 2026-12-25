"""Where our receivers cannot see: a map of blind cells learned from recorded silences.

OpenSky is fed by volunteer receivers, and some regions (e.g. northern Anatolia around
40 N) have few of them: aircraft at cruise altitude go silent there every hour.
"""

import math
from collections.abc import Iterable

# Measured on the 1-hour recording (map from the first 30 min, alarms in the second):
# 0.1 deg left 39 of 49 alarms; 0.5 deg left 26 and hid 15 % of high-altitude reports;
# 2 deg left 3 but hid 71 %. 0.5 deg (about 55 km) halves the alarms and keeps most of
# the airspace visible.
COVERAGE_CELL_DEG = 0.5

Cell = tuple[int, int]


def cell_of(latitude_deg: float, longitude_deg: float) -> Cell:
    """The grid cell a point falls in: its row and column counted in COVERAGE_CELL_DEG."""
    return (
        math.floor(latitude_deg / COVERAGE_CELL_DEG),
        math.floor(longitude_deg / COVERAGE_CELL_DEG),
    )


def learn_blind_cells(silence_positions: Iterable[tuple[float, float]]) -> frozenset[Cell]:
    """Every cell where at least one recorded silence started."""
    return frozenset(cell_of(lat, lon) for lat, lon in silence_positions)
