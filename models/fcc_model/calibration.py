"""Calibration visuals: production score vs next-season FPPG."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from .projections import VALIDATED_POSITIONS
from .stats import linear_regression, round1
from .transitions import collect_score_transition_pairs


def calibration_pairs(
    scores: pd.DataFrame, seasons: list[str], position: str
) -> pd.DataFrame:
    return collect_score_transition_pairs(scores, position, seasons)


def calibration_fit_line(pairs: pd.DataFrame) -> tuple[float, float]:
    if pairs.empty:
        return 0.0, 0.0
    fit = linear_regression(
        pairs["productionScore"].tolist(),
        pairs["fppgNext"].tolist(),
    )
    return fit.intercept, fit.slope


def plot_calibration_grid(
    scores: pd.DataFrame,
    seasons: list[str],
    *,
    positions: tuple[str, ...] = VALIDATED_POSITIONS,
) -> plt.Figure:
    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    for ax, pos in zip(axes.ravel(), positions, strict=True):
        pairs = calibration_pairs(scores, seasons, pos)
        if pairs.empty:
            ax.set_title(f"{pos} (no pairs)")
            continue
        ax.scatter(
            pairs["productionScore"],
            pairs["fppgNext"],
            alpha=0.35,
            s=18,
        )
        intercept, slope = calibration_fit_line(pairs)
        xs = [pairs["productionScore"].min(), pairs["productionScore"].max()]
        ys = [intercept + slope * x for x in xs]
        ax.plot(xs, ys, color="C1", linewidth=2, label="OLS")
        fit = linear_regression(
            pairs["productionScore"].tolist(),
            pairs["fppgNext"].tolist(),
        )
        ax.set_title(
            f"{pos} n={len(pairs)}  "
            f"slope={round1(slope, 3)}  r²={round1(fit.r2, 3)}"
        )
        ax.set_xlabel("productionScore (season N)")
        ax.set_ylabel("FPPG (season N+1)")
        ax.legend(loc="upper left", fontsize=8)
    fig.suptitle("Calibration: score → next-year FPPG", y=1.02)
    fig.tight_layout()
    return fig