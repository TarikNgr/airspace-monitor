"""Tests for the Isolation Forest detector."""

import numpy as np
import pandas as pd

from airspace_monitor.anomaly.detector import EPISODE_GAP_S, fit_detector, outlier_events
from airspace_monitor.anomaly.features import FEATURE_COLUMNS

ORDINARY = (0.0, 5.0, 10)  # altitude loss, turn, silence
STRANGE = (5_000.0, 300.0, 300)  # beyond ordinary traffic on every feature


def ordinary_traffic(reports: int = 5_000, seed: int = 0) -> pd.DataFrame:
    """Feature rows of ordinary flights: small losses, small turns, 5-15 s report gaps."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "icao24": ["normal"] * reports,
            "snapshot_time_s": np.arange(reports) * 10,
            "altitude_loss_m": rng.exponential(200, reports),
            "turn_deg": rng.exponential(10, reports),
            "silence_s": rng.integers(5, 15, reports),
        }
    )


def one_aircraft(rows: list[tuple[float, float, int]], step_s: int = 10) -> pd.DataFrame:
    """Feature rows of one aircraft, one report every step_s."""
    frame = pd.DataFrame(rows, columns=FEATURE_COLUMNS)
    frame.insert(0, "icao24", "4b1805")
    frame.insert(1, "snapshot_time_s", [step_s * (i + 1) for i in range(len(rows))])
    return frame


def test_ordinary_reports_raise_no_alarm() -> None:
    model = fit_detector(ordinary_traffic())
    assert outlier_events(model, one_aircraft([ORDINARY] * 30)) == []


def test_a_report_beyond_ordinary_traffic_on_every_feature_is_an_outlier() -> None:
    model = fit_detector(ordinary_traffic())
    events = outlier_events(model, one_aircraft([ORDINARY] * 10 + [STRANGE] + [ORDINARY] * 10))
    assert [(e.icao24, e.kind, e.time_s) for e in events] == [("4b1805", "outlier", 110)]


def test_the_model_does_not_extrapolate_beyond_the_training_range() -> None:
    # Splits are drawn between the training minimum and maximum, so every value past the
    # largest training turn lands in the same leaf: 900 deg looks exactly as strange as
    # the largest ordinary turn. This is why injected circles are hard for the model.
    traffic = ordinary_traffic()
    model = fit_detector(traffic)
    largest_turn_deg = traffic["turn_deg"].max()
    probe = one_aircraft([(0.0, largest_turn_deg, 10), (0.0, 900.0, 10), (0.0, 2_000.0, 10)])
    scores = model.score_samples(probe[FEATURE_COLUMNS])
    assert scores[0] == scores[1] == scores[2]


def test_consecutive_outlier_reports_are_one_episode() -> None:
    # A whole holding pattern: every report of it is an outlier, one alarm.
    model = fit_detector(ordinary_traffic())
    events = outlier_events(model, one_aircraft([ORDINARY] * 5 + [STRANGE] * 30 + [ORDINARY] * 5))
    assert [e.time_s for e in events] == [60]


def test_a_single_ordinary_report_does_not_split_an_episode() -> None:
    model = fit_detector(ordinary_traffic())
    rows = [STRANGE] * 10 + [ORDINARY] + [STRANGE] * 10
    assert len(outlier_events(model, one_aircraft(rows))) == 1


def test_outliers_further_apart_than_the_episode_gap_are_two_episodes() -> None:
    model = fit_detector(ordinary_traffic())
    quiet_reports = EPISODE_GAP_S // 10 + 1
    rows = [STRANGE] + [ORDINARY] * quiet_reports + [STRANGE]
    assert len(outlier_events(model, one_aircraft(rows))) == 2


def test_the_same_seed_gives_the_same_model() -> None:
    probe = one_aircraft([ORDINARY, (1_000.0, 50.0, 30), STRANGE])
    first = fit_detector(ordinary_traffic(), seed=7).score_samples(probe[FEATURE_COLUMNS])
    second = fit_detector(ordinary_traffic(), seed=7).score_samples(probe[FEATURE_COLUMNS])
    assert np.array_equal(first, second)


def test_no_feature_rows_means_no_events() -> None:
    model = fit_detector(ordinary_traffic())
    assert outlier_events(model, one_aircraft([])) == []
