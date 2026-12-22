"""Tests for writing and reading Parquet recording sessions."""

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from airspace_monitor.ingest.models import parse_state
from airspace_monitor.ingest.storage import SCHEMA, read_session, states_to_frame, write_part

FULL = parse_state([
    "4b1805", "THY1234 ", "Turkey", 100, 101, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
])  # fmt: skip
SPARSE = replace(
    FULL, callsign=None, time_position_s=None, latitude_deg=None, longitude_deg=None, squawk=None
)


def test_frame_has_schema_columns_and_types() -> None:
    frame = states_to_frame([FULL, SPARSE], snapshot_time_s=105)

    assert list(frame.columns) == list(SCHEMA)
    assert {name: str(dtype) for name, dtype in frame.dtypes.items()} == SCHEMA
    assert list(frame["snapshot_time_s"]) == [105, 105]


def test_empty_snapshot_still_has_columns() -> None:
    frame = states_to_frame([], snapshot_time_s=105)

    assert frame.empty
    assert list(frame.columns) == list(SCHEMA)


def test_round_trip_keeps_values_and_missing_fields(tmp_path: Path) -> None:
    frame = states_to_frame([FULL, SPARSE], snapshot_time_s=105)

    write_part(frame, tmp_path, part_index=1)
    loaded = read_session(tmp_path)

    pd.testing.assert_frame_equal(loaded, frame)
    assert pd.isna(loaded.loc[1, "latitude_deg"])


def test_parts_are_read_in_recording_order(tmp_path: Path) -> None:
    write_part(states_to_frame([FULL], snapshot_time_s=200), tmp_path, part_index=2)
    write_part(states_to_frame([FULL], snapshot_time_s=100), tmp_path, part_index=1)

    loaded = read_session(tmp_path)

    assert list(loaded["snapshot_time_s"]) == [100, 200]


def test_unfinished_tmp_file_is_ignored(tmp_path: Path) -> None:
    write_part(states_to_frame([FULL], snapshot_time_s=100), tmp_path, part_index=1)
    (tmp_path / "part-0002.parquet.tmp").write_bytes(b"half-written")

    loaded = read_session(tmp_path)

    assert len(loaded) == 1


def test_read_session_without_parts_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_session(tmp_path)
