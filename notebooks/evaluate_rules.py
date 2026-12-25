"""Precision, recall and false alarms per hour: the four rules and the Isolation Forest.

The coverage map is learned from the first half of the recording. Everything is judged
on the second half: the rules run on the real traffic, with known anomalies injected
into randomly chosen aircraft (one per aircraft). Only high-priority events count as
alarms, so a switch-off injected into a blind cell is a miss.

Precision depends on how many anomalies we inject, so the false alarms per hour of the
real traffic are reported next to it: that number belongs to the rule alone.

Run: python notebooks/evaluate_rules.py [session_dir]
"""

import random
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from airspace_monitor.anomaly import detector
from airspace_monitor.anomaly.coverage import learn_blind_cells
from airspace_monitor.anomaly.features import window_features
from airspace_monitor.anomaly.inject import (
    inject_circling,
    inject_dive,
    inject_silence,
    inject_squawk,
)
from airspace_monitor.anomaly.metrics import score_events
from airspace_monitor.anomaly.rules import (
    CIRCLING_WINDOW_S,
    MIN_EDGE_DISTANCE_KM,
    MIN_SILENCE_ALTITUDE_M,
    AnomalyEvent,
    altitude_loss_events,
    circling_events,
    edge_distance_km,
    emergency_squawk_events,
    signal_loss_events,
)
from airspace_monitor.ingest.storage import read_session

DEFAULT_SESSION = Path("data/sessions/20261222T181800Z")
SEED = 42
MAX_INJECTIONS = 50
SILENCE_S = 180
DIVE_RATE_MPS = 30.0
DIVE_S = 120
# Emergency descents start from cruise; "level" means within 2 m/s of zero.
CRUISE_ALTITUDE_M = 7000.0
LEVEL_RATE_MPS = 2.0

# Alarm budgets swept for the Isolation Forest: share of training reports flagged.
OUTLIER_SHARES = [0.001, 0.003, 0.01, 0.03]
# Reports normally come every 10-20 s; a longer gap means the aircraft was out of view.
MAX_REPORT_GAP_S = 30

Rule = Callable[[pd.DataFrame], list[AnomalyEvent]]
Injector = Callable[[pd.DataFrame, int], tuple[pd.DataFrame, AnomalyEvent]]


def load(session: Path) -> pd.DataFrame:
    return (
        read_session(session)
        .drop_duplicates(["snapshot_time_s", "icao24"])
        .sort_values(["icao24", "snapshot_time_s"])
    )


def reported_throughout(times_s: np.ndarray, start_s: int, duration_s: int) -> bool:
    """Whether reports cover [start_s, start_s + duration_s] without a long gap."""
    edges = np.concatenate([[start_s], times_s, [start_s + duration_s]])
    return len(times_s) > 0 and bool(np.diff(edges).max() <= MAX_REPORT_GAP_S)


def alarms(histories: dict[str, pd.DataFrame], rule: Rule) -> list[AnomalyEvent]:
    """The high-priority events of one rule over all aircraft."""
    return [e for h in histories.values() for e in rule(h) if e.priority == "high"]


def candidate_starts(
    histories: dict[str, pd.DataFrame], eligible: Callable[[pd.DataFrame], pd.Series]
) -> dict[str, list[int]]:
    """For each aircraft, the report times at which an injection may start."""
    starts = {}
    for icao24, history in histories.items():
        times = history.loc[eligible(history), "snapshot_time_s"].astype(int).tolist()
        if times:
            starts[icao24] = times
    return starts


def evaluate(
    name: str,
    histories: dict[str, pd.DataFrame],
    rule: Rule,
    injector: Injector,
    eligible: Callable[[pd.DataFrame], pd.Series],
    hours: float,
    injection: str,
) -> dict[str, object]:
    # One random stream per kind of injection: the rule and the model see the same aircraft
    # and the same start times for it.
    rng = random.Random(f"{SEED}:{injection}")
    clean_alarms = len(alarms(histories, rule))
    starts = candidate_starts(histories, eligible)
    chosen = rng.sample(sorted(starts), min(MAX_INJECTIONS, len(starts)))
    injected = dict(histories)
    truths = []
    for icao24 in chosen:
        injected[icao24], truth = injector(histories[icao24], rng.choice(starts[icao24]))
        truths.append(truth)
    score = score_events(truths, alarms(injected, rule))
    return {
        "rule": name,
        "injected": len(truths),
        "found": score.true_positives,
        "missed": score.false_negatives,
        "recall": score.recall,
        "false alarms": score.false_positives,
        "false alarms / h (real traffic)": clean_alarms / hours,
        "precision": score.precision,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    session = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SESSION
    recording = load(session)
    start_s = int(recording["snapshot_time_s"].min())
    end_s = int(recording["snapshot_time_s"].max())
    split_s = start_s + (end_s - start_s) // 2
    train = recording[recording["snapshot_time_s"] < split_s]
    test = recording[recording["snapshot_time_s"] >= split_s]
    hours = (end_s - split_s) / 3600

    # Coverage map from the first half: where did silences start?
    by_contact = train.set_index(["icao24", "snapshot_time_s"])
    blind = learn_blind_cells(
        tuple(by_contact.loc[(e.icao24, e.time_s), ["latitude_deg", "longitude_deg"]])
        for _, h in train.groupby("icao24")
        for e in signal_loss_events(h, split_s - 1)
    )

    histories = {icao24: h for icao24, h in test.groupby("icao24")}

    def airborne(h: pd.DataFrame) -> pd.Series:
        return ~h["on_ground"]

    def cruising(h: pd.DataFrame) -> pd.Series:
        # The aircraft must stay in view for the whole dive: one that leaves the box
        # halfway would be a miss of the evaluation, not of the rule.
        times_s = h["snapshot_time_s"].to_numpy()
        seen_through = [
            reported_throughout(times_s[(times_s >= t) & (times_s <= t + DIVE_S)], t, DIVE_S)
            for t in times_s
        ]
        return (
            airborne(h)
            & (h["baro_altitude_m"] >= CRUISE_ALTITUDE_M)
            & (h["vertical_rate_mps"].abs() <= LEVEL_RATE_MPS)
            & pd.Series(seen_through, index=h.index)
        ).fillna(False)

    def silence_scope(h: pd.DataFrame) -> pd.Series:
        # Inside the rule's scope (high, away from the box edge), blind cells included.
        edge_km = [
            edge_distance_km(lat, lon)
            for lat, lon in zip(h["latitude_deg"], h["longitude_deg"], strict=True)
        ]
        in_scope = (
            airborne(h)
            & (h["baro_altitude_m"] >= MIN_SILENCE_ALTITUDE_M)
            & (pd.Series(edge_km, index=h.index) >= MIN_EDGE_DISTANCE_KM)
        ).fillna(False)
        # The silence's last contact is the report before the start: it must be in scope
        # too (not the first report of the test half, not a ground report before take-off).
        # And the whole silence must fit before the recording ends, or no rule could see it.
        fits = h["snapshot_time_s"] <= end_s - SILENCE_S
        return in_scope & in_scope.shift(1, fill_value=False) & fits

    def until_the_end(h: pd.DataFrame) -> pd.Series:
        # The circle runs to the last report: only aircraft still seen when the recording
        # ends, with a full window of reports left.
        seen_at_end = h["snapshot_time_s"].max() >= end_s - 30
        room = h["snapshot_time_s"] <= end_s - CIRCLING_WINDOW_S
        known = h["velocity_mps"].notna() & h["true_track_deg"].notna()
        return (airborne(h) & room & known & seen_at_end).fillna(False)

    dive = (lambda h, t: inject_dive(h, t, DIVE_RATE_MPS, DIVE_S), cruising)
    silence = (lambda h, t: inject_silence(h, t, SILENCE_S), silence_scope)
    circle = (inject_circling, until_the_end)

    def run(name: str, rule: Rule, injection: str, how: tuple) -> dict[str, object]:
        injector, eligible = how
        return evaluate(name, histories, rule, injector, eligible, hours, injection)

    rules = [
        run("emergency squawk", emergency_squawk_events, "squawk", (inject_squawk, airborne)),
        run("altitude loss", altitude_loss_events, "dive", dive),
        run("signal loss", lambda h: signal_loss_events(h, end_s, blind), "silence", silence),
        run("circling", circling_events, "circle", circle),
    ]
    print(f"Test half: {hours * 60:.0f} min, {len(histories)} aircraft, seed {SEED}")
    print("\nRules")
    print(pd.DataFrame(rules).set_index("rule").to_string(float_format=lambda x: f"{x:.2f}"))

    # The Isolation Forest, fit on the first half only, on the same injections. It does
    # not know the kind of an anomaly, so each detection takes the kind it is scored
    # against. Squawk is left out: the code itself is the answer (leakage).
    train_features = pd.concat(
        [window_features(h) for _, h in train.groupby("icao24")], ignore_index=True
    )
    models = []
    for share in OUTLIER_SHARES:
        detector.TRAINING_OUTLIER_SHARE = share
        model = detector.fit_detector(train_features)
        for name, injection, how, kind in [
            ("dive", "dive", dive, "altitude_loss"),
            ("silence", "silence", silence, "signal_loss"),
            ("circling", "circle", circle, "circling"),
        ]:

            def as_kind(h: pd.DataFrame, model=model, kind=kind) -> list[AnomalyEvent]:
                events = detector.outlier_events(model, window_features(h))
                return [replace(e, kind=kind) for e in events]

            row = run(name, as_kind, injection, how)
            models.append({"outlier share": share, **row})
    print("\nIsolation Forest (false alarms / h is the same detector for every row)")
    table = pd.DataFrame(models).rename(columns={"rule": "injected anomaly"})
    print(
        table.set_index(["outlier share", "injected anomaly"]).to_string(
            float_format=lambda x: f"{x:.2f}"
        )
    )


if __name__ == "__main__":
    main()
