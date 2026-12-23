"""Decide which OpenSky state vectors are usable for tracking."""

from collections import Counter
from collections.abc import Iterable

from airspace_monitor.ingest.models import StateVector

# A position older than this is not where the aircraft is now. OpenSky still sends such
# positions (19.6 % of reports in the 1-hour recording of 2026-12-22), so we filter them here.
# 15 s is a first guess; revisit in phase 3 when the tracker uses the report timestamps.
MAX_POSITION_AGE_S = 15


def reject_reason(
    state: StateVector, now_s: int, max_position_age_s: int = MAX_POSITION_AGE_S
) -> str | None:
    """Return why a state is unusable for tracking, or None if it is usable.

    `now_s` should be the `time` field of the OpenSky response, not the local clock.
    """
    if state.latitude_deg is None or state.longitude_deg is None:
        return "no_position"
    if state.on_ground:
        return "on_ground"
    if state.time_position_s is None or now_s - state.time_position_s > max_position_age_s:
        return "stale_position"
    return None


def split_valid(
    states: Iterable[StateVector], now_s: int, max_position_age_s: int = MAX_POSITION_AGE_S
) -> tuple[list[StateVector], Counter[str]]:
    """Split states into usable ones and a count of rejection reasons."""
    valid: list[StateVector] = []
    rejected: Counter[str] = Counter()
    for state in states:
        reason = reject_reason(state, now_s, max_position_age_s)
        if reason is None:
            valid.append(state)
        else:
            rejected[reason] += 1
    return valid, rejected
