"""Isolation Forest over the window features: learns ordinary traffic, flags what stands out.

Unlike the rules it has no thresholds of its own and no idea what an anomaly is: it is fit
on recorded traffic only, and a report is an outlier when random splits isolate it fast.
"""

import pandas as pd
from sklearn.ensemble import IsolationForest

from airspace_monitor.anomaly.features import FEATURE_COLUMNS, FEATURE_WINDOW_S
from airspace_monitor.anomaly.rules import AnomalyEvent

# 100 trees: the scikit-learn default and the value in the original paper (Liu et al., 2008).
N_TREES = 100
# The alarm budget: the share of ordinary training reports allowed to score as outliers.
# Measured on the recording (see docs/results-phase4.md).
TRAINING_OUTLIER_SHARE = 0.001
# Outlier reports of one aircraft closer than one feature window belong to one episode.
EPISODE_GAP_S = FEATURE_WINDOW_S


def fit_detector(features: pd.DataFrame, seed: int = 0) -> IsolationForest:
    """Learn how ordinary traffic looks; features must not contain the test data."""
    model = IsolationForest(
        n_estimators=N_TREES, contamination=TRAINING_OUTLIER_SHARE, random_state=seed
    )
    return model.fit(features[FEATURE_COLUMNS])


def outlier_events(model: IsolationForest, features: pd.DataFrame) -> list[AnomalyEvent]:
    """One event per episode of outlier reports of one aircraft (features of one aircraft)."""
    if features.empty:
        return []
    is_outlier = model.predict(features[FEATURE_COLUMNS]) == -1
    events: list[AnomalyEvent] = []
    last_outlier_s = None
    for row, outlier in zip(features.itertuples(), is_outlier, strict=True):
        if not outlier:
            continue
        if last_outlier_s is None or row.snapshot_time_s - last_outlier_s > EPISODE_GAP_S:
            detail = ", ".join(f"{c}={getattr(row, c):.0f}" for c in FEATURE_COLUMNS)
            events.append(AnomalyEvent(row.icao24, "outlier", row.snapshot_time_s, detail))
        last_outlier_s = row.snapshot_time_s
    return events
