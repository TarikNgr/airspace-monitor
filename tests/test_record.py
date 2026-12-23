"""Tests for the recording loop: fake OpenSky, fake clock, no waiting."""

import threading
from pathlib import Path
from typing import Any

from airspace_monitor.ingest.opensky import TURKEY_BBOX, CreditsExhaustedError
from airspace_monitor.ingest.record import record_session
from airspace_monitor.ingest.storage import read_session

ROW = [
    "4b1805", "THY1234 ", "Turkey", 100, 100, 32.85, 39.93, 10668.0, False,
    240.5, 87.3, -0.33, None, 10900.0, "1234", False, 0,
]  # fmt: skip


class FakeTime:
    """A clock that only moves when the code sleeps, or when a fake request takes time."""

    def __init__(self) -> None:
        self.now_s = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now_s

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now_s += seconds


class FakeOpenSky:
    """Returns one aircraft per call; each call takes `request_time_s` of fake time."""

    def __init__(
        self,
        fake_time: FakeTime,
        request_time_s: float = 0.0,
        fail_on_call: int | None = None,
        snapshot_times_s: list[int] | None = None,
    ) -> None:
        self.fake_time = fake_time
        self.request_time_s = request_time_s
        self.fail_on_call = fail_on_call
        self.snapshot_times_s = snapshot_times_s
        self.calls = 0

    def get_states(self, bbox: dict[str, float]) -> dict[str, Any]:
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise CreditsExhaustedError(3600.0)
        self.fake_time.now_s += self.request_time_s
        if self.snapshot_times_s is not None:
            snapshot_time_s = self.snapshot_times_s[self.calls - 1]
        else:
            snapshot_time_s = 1000 + 10 * self.calls
        return {"time": snapshot_time_s, "states": [ROW]}


def run(tmp_path: Path, source: FakeOpenSky, fake_time: FakeTime, **kwargs: Any) -> int:
    return record_session(
        source, TURKEY_BBOX, tmp_path, clock=fake_time.clock, sleep=fake_time.sleep, **kwargs
    )


def test_records_one_snapshot_per_interval(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time)

    count = run(tmp_path, source, fake_time, duration_s=60, poll_interval_s=10)

    assert count == 6
    assert list(read_session(tmp_path)["snapshot_time_s"]) == [1010, 1020, 1030, 1040, 1050, 1060]


def test_writes_full_parts_and_the_remainder(tmp_path: Path) -> None:
    fake_time = FakeTime()

    run(tmp_path, FakeOpenSky(fake_time), fake_time, duration_s=60, snapshots_per_part=4)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["part-0001.parquet", "part-0002.parquet"]
    assert len(read_session(tmp_path)) == 6


def test_sleep_subtracts_request_time(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time, request_time_s=3.0)

    run(tmp_path, source, fake_time, duration_s=20, poll_interval_s=10)

    assert fake_time.sleeps == [7.0, 7.0]


def test_credits_exhausted_stops_and_keeps_data(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time, fail_on_call=3)

    count = run(tmp_path, source, fake_time, duration_s=600, snapshots_per_part=30)

    assert count == 2
    assert len(read_session(tmp_path)) == 2


def test_repeated_snapshot_is_skipped(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time, snapshot_times_s=[1010, 1010, 1020, 1030, 1030, 1040])

    count = run(tmp_path, source, fake_time, duration_s=60, poll_interval_s=10)

    assert count == 4
    assert list(read_session(tmp_path)["snapshot_time_s"]) == [1010, 1020, 1030, 1040]


def test_each_new_snapshot_is_passed_to_on_snapshot(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time, snapshot_times_s=[1010, 1010, 1020])
    seen: list[tuple[int, int]] = []

    run(
        tmp_path, source, fake_time, duration_s=30, poll_interval_s=10,
        on_snapshot=lambda time_s, rows: seen.append((time_s, len(rows))),
    )  # fmt: skip

    assert seen == [(1010, 1), (1020, 1)]


def test_stop_event_ends_the_loop_and_keeps_data(tmp_path: Path) -> None:
    fake_time = FakeTime()
    source = FakeOpenSky(fake_time)
    stop = threading.Event()

    def stop_after_two(time_s: int, rows: object) -> None:
        if time_s == 1020:
            stop.set()

    count = run(tmp_path, source, fake_time, duration_s=600, on_snapshot=stop_after_two, stop=stop)

    assert count == 2
    assert len(read_session(tmp_path)) == 2
