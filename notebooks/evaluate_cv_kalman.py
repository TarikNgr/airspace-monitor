"""Measure the constant-velocity Kalman filter on synthetic flights with a known true path.

Prints a Markdown table and writes two figures to docs/img/.
Run: python notebooks/evaluate_cv_kalman.py
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write image files only, no window

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.ticker import FixedLocator, NullLocator  # noqa: E402

from airspace_monitor.sim.trajectory import (  # noqa: E402
    Measurement,
    State,
    fly_straight,
    fly_turn,
    measure,
)
from airspace_monitor.tracking.kalman import ConstantVelocityKalman, Matrix  # noqa: E402
from airspace_monitor.tracking.metrics import position_rmse_m  # noqa: E402

IMG_DIR = Path(__file__).resolve().parents[1] / "docs" / "img"
NOISE_STD_M = 50.0  # sensor noise per axis
DT_S = 10.0  # one report every 10 s, like our OpenSky polling
SEED = 1
ACCEL_STDS_MPS2 = [0.05, 0.1, 0.3, 1.0, 3.0, 10.0]
LOW_Q, HIGH_Q = 0.05, 3.0  # the two settings drawn on the track figure

# Reference palette (validated for colour-blind readers): slot 1 blue, slot 2 orange.
BLUE, ORANGE = "#257de0", "#f47230"
TRUTH_INK, REPORT_INK, GRID_INK, TEXT_INK = "#2b2b2b", "#9c9c9c", "#e6e6e6", "#4a4a4a"


def straight_flight() -> list[State]:
    """20 minutes eastbound at 200 m/s."""
    return fly_straight(State(0.0, 0.0, 0.0, 200.0, 0.0), duration_s=1200, dt_s=DT_S)


def turning_flight() -> list[State]:
    """5 min straight, a 180 degree turn at 3 deg/s, 5 min straight back."""
    first = fly_straight(State(0.0, 0.0, 0.0, 200.0, 0.0), duration_s=300, dt_s=DT_S)
    turn = fly_turn(first[-1], turn_rate_dps=3, duration_s=60, dt_s=DT_S)
    back = fly_straight(turn[-1], duration_s=300, dt_s=DT_S)
    return first + turn + back


def positions_m(points: list[State] | list[Measurement]) -> Matrix:
    return np.array([[p.east_m, p.north_m] for p in points])


def run_filter(reports: list[Measurement], accel_std_mps2: float) -> Matrix:
    """Filtered positions, one per report after the first."""
    first = reports[0]
    kf = ConstantVelocityKalman(first.east_m, first.north_m, NOISE_STD_M, accel_std_mps2)
    estimates = []
    for previous, report in zip(reports, reports[1:], strict=False):
        kf.predict(report.time_s - previous.time_s)
        kf.update(report.east_m, report.north_m)
        estimates.append(kf.x[:2].copy())
    return np.array(estimates)


def evaluate() -> dict[str, dict[float | str, float]]:
    """RMSE in metres per scenario: the raw reports, then the filter at each Q setting."""
    results: dict[str, dict[float | str, float]] = {}
    for name, truth in [("Düz uçuş", straight_flight()), ("Dönüşlü uçuş", turning_flight())]:
        reports = measure(truth, NOISE_STD_M, SEED)
        true_m = positions_m(truth)[1:]
        row: dict[float | str, float] = {"raw": position_rmse_m(positions_m(reports)[1:], true_m)}
        for accel in ACCEL_STDS_MPS2:
            row[accel] = position_rmse_m(run_filter(reports, accel), true_m)
        results[name] = row
    return results


def print_table(results: dict[str, dict[float | str, float]]) -> None:
    names = list(results)
    print("| `accel_std_mps2` | " + " | ".join(f"{n} RMSE" for n in names) + " |")
    print("|---|" + "---|" * len(names))
    print("| ham ölçüm | " + " | ".join(f"{results[n]['raw']:.0f} m" for n in names) + " |")
    for accel in ACCEL_STDS_MPS2:
        print(f"| {accel} | " + " | ".join(f"{results[n][accel]:.0f} m" for n in names) + " |")


def style(ax: plt.Axes) -> None:
    ax.grid(color=GRID_INK, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(REPORT_INK)
    ax.tick_params(colors=TEXT_INK, labelsize=9)


def plot_track() -> Path:
    truth = turning_flight()
    reports = measure(truth, NOISE_STD_M, SEED)
    true_km = positions_m(truth) / 1000
    reports_km = positions_m(reports) / 1000
    low_km = run_filter(reports, LOW_Q) / 1000
    high_km = run_filter(reports, HIGH_Q) / 1000

    fig, ax = plt.subplots(figsize=(8, 3.3), dpi=120)
    style(ax)
    ax.scatter(*reports_km.T, s=9, color=REPORT_INK, label="ham ölçüm (σ = 50 m)", zorder=2)
    ax.plot(*true_km.T, color=TRUTH_INK, linewidth=2, label="gerçek yol", zorder=3)
    ax.plot(*low_km.T, color=BLUE, linewidth=2, label=f"Kalman, Q küçük ({LOW_Q})", zorder=4)
    ax.plot(*high_km.T, color=ORANGE, linewidth=2, label=f"Kalman, Q büyük ({HIGH_Q})", zorder=4)
    ax.set_aspect("equal")
    ax.set_xlim(30, 68)  # the turn and the way out of it; before 30 km all lines overlap
    ax.set_ylim(-1.5, 9.5)
    ax.set_xlabel("doğu (km)", color=TEXT_INK)
    ax.set_ylabel("kuzey (km)", color=TEXT_INK)
    ax.set_title(
        "Dönüşlü uçuş: gerçek yol, ham ölçümler ve iki Q ayarı",
        loc="left",
        fontsize=11,
        color=TRUTH_INK,
    )
    ax.legend(
        frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(1.01, 1), labelcolor=TEXT_INK
    )
    fig.text(
        0.01, 0.01, "Sentetik veri: 200 m/s, 3°/s dönüş, 10 sn'de bir ölçüm.", fontsize=8,
        color=REPORT_INK,
    )  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path = IMG_DIR / "cv_kalman_turn.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_q_sweep(results: dict[str, dict[float | str, float]]) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=120)
    style(ax)
    for (name, row), color in zip(results.items(), [BLUE, ORANGE], strict=True):
        rmse = [row[a] for a in ACCEL_STDS_MPS2]
        ax.plot(ACCEL_STDS_MPS2, rmse, color=color, linewidth=2, marker="o", markersize=5)
        ax.annotate(
            name, (ACCEL_STDS_MPS2[0], rmse[0]), xytext=(-6, 0), textcoords="offset points",
            ha="right", va="center", fontsize=9, color=TEXT_INK,
        )  # fmt: skip
    raw_m = results["Düz uçuş"]["raw"]
    ax.axhline(raw_m, color=REPORT_INK, linewidth=1, linestyle="--")
    ax.annotate(
        f"ham ölçüm ≈ {raw_m:.0f} m", (ACCEL_STDS_MPS2[1], raw_m), xytext=(0, 5),
        textcoords="offset points", ha="left", fontsize=9, color=TEXT_INK,
    )  # fmt: skip
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.012, 14)
    ax.set_xticks(ACCEL_STDS_MPS2, [str(a) for a in ACCEL_STDS_MPS2])
    ax.xaxis.set_minor_locator(NullLocator())
    y_ticks_m = [30, 50, 100, 200, 500, 1000, 2000]
    ax.yaxis.set_major_locator(FixedLocator(y_ticks_m))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_yticklabels([str(v) for v in y_ticks_m])
    ax.set_ylim(30, 2000)
    ax.set_xlabel("accel_std_mps2 (Q ayarı, log ölçek)", color=TEXT_INK)
    ax.set_ylabel("konum RMSE (m, log ölçek)", color=TEXT_INK)
    ax.set_title(
        "Konum RMSE'si, Q ayarına göre: sabit hızlı Kalman filtresi",
        loc="left",
        fontsize=11,
        color=TRUTH_INK,
    )
    ax.legend(
        [plt.Line2D([], [], color=c, linewidth=2) for c in (BLUE, ORANGE)],
        list(results),
        frameon=False,
        fontsize=9,
        labelcolor=TEXT_INK,
    )
    fig.tight_layout()
    path = IMG_DIR / "cv_kalman_q_sweep.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Turkish letters in the Windows console
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    results = evaluate()
    print_table(results)
    print(f"\nWrote {plot_track()}")
    print(f"Wrote {plot_q_sweep(results)}")


if __name__ == "__main__":
    main()
