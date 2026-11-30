"""Do the shipped floor/ceiling bands cover what they claim on unseen seasons?

The shipped projection adds one constant offset (the 20th and 80th percentile of
out-of-fold residuals) to every player's points per game, so the band should hold
the next-season result about 60% of the time, 20% below the floor and 20% above
the ceiling. This module checks that honestly: for each held-out transition the
offsets are re-estimated from the other transitions only (with an inner
leave-one-transition-out so residuals are out-of-sample), then coverage is
measured on the held-out season.

It also asks whether spread grows with projected level, which a constant offset
cannot represent, by comparing against a proportional band (offsets are
percentiles of residual / prediction).

`scaled` was added after seeing that neither of those fits (a post-hoc diagnostic,
not a pre-registered test): the residual spread is modelled as a linear function of
the prediction, and offsets are percentiles of residual / modelled spread.

Pre-registered rule, fixed before looking at results. A method is "calibrated"
at a position only if ALL of:

- pooled coverage is within `COVERAGE_TOLERANCE` points of the nominal 60%,
- pooled below-floor and above-ceiling rates are each within the tolerance of 20%,
- coverage in each predicted-level tercile is within the tolerance of 60%.

Run: `uv run python -m fcc_model.band_experiment`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .io import load_production_scores
from .projections import CEILING_QUANTILE, FLOOR_QUANTILE, MIN_OBSERVATIONS
from .transitions import collect_score_transition_pairs

POSITIONS = ("QB", "RB", "WR", "TE")
METHODS = ("constant", "proportional", "scaled")
NOMINAL = 100 * (CEILING_QUANTILE - FLOOR_QUANTILE)
NOMINAL_TAIL = 100 * FLOOR_QUANTILE
COVERAGE_TOLERANCE = 10.0
LEVEL_BINS = 3


def _fit_line(train: pd.DataFrame) -> tuple[float, float]:
    slope, intercept = np.polyfit(train["fppg"], train["fppgNext"], 1)
    return float(intercept), float(slope)


def _predict(train: pd.DataFrame, frame: pd.DataFrame) -> np.ndarray:
    intercept, slope = _fit_line(train)
    return intercept + slope * frame["fppg"].to_numpy()


def _out_of_sample_residuals(train: pd.DataFrame) -> pd.DataFrame:
    """Prediction and residual per training row, from fits that exclude its season."""
    parts = []
    for transition in sorted(train["transition"].unique()):
        inner_train = train[train["transition"] != transition]
        inner_test = train[train["transition"] == transition]
        if len(inner_train) < MIN_OBSERVATIONS:
            continue
        predicted = _predict(inner_train, inner_test)
        parts.append(
            pd.DataFrame(
                {
                    "pred": predicted,
                    "resid": inner_test["fppgNext"].to_numpy() - predicted,
                }
            )
        )
    return pd.concat(parts, ignore_index=True)


def band_rows(pairs: pd.DataFrame, position: str) -> pd.DataFrame:
    """Held-out rows with the floor/ceiling each method would have shipped."""
    rows = []
    for transition in sorted(pairs["transition"].unique()):
        train = pairs[pairs["transition"] != transition]
        test = pairs[pairs["transition"] == transition]
        if len(train) < MIN_OBSERVATIONS or test.empty:
            continue
        residuals = _out_of_sample_residuals(train)
        if residuals.empty:
            continue

        low, high = (
            float(residuals["resid"].quantile(FLOOR_QUANTILE)),
            float(residuals["resid"].quantile(CEILING_QUANTILE)),
        )
        positive = residuals[residuals["pred"] > 0]
        ratio = positive["resid"] / positive["pred"]
        ratio_low, ratio_high = (
            float(ratio.quantile(FLOOR_QUANTILE)),
            float(ratio.quantile(CEILING_QUANTILE)),
        )

        slope, intercept = np.polyfit(residuals["pred"], residuals["resid"].abs(), 1)
        floor_scale = float(residuals["resid"].abs().mean()) * 0.25
        scale = np.maximum(intercept + slope * residuals["pred"], floor_scale)
        z = residuals["resid"] / scale
        z_low, z_high = (
            float(z.quantile(FLOOR_QUANTILE)),
            float(z.quantile(CEILING_QUANTILE)),
        )

        predicted = _predict(train, test)
        test_scale = np.maximum(intercept + slope * predicted, floor_scale)
        frame = pd.DataFrame(
            {
                "position": position,
                "transition": transition,
                "pred": predicted,
                "actual": test["fppgNext"].to_numpy(),
            }
        )
        frame["constant_floor"] = predicted + low
        frame["constant_ceiling"] = predicted + high
        frame["proportional_floor"] = predicted * (1 + ratio_low)
        frame["proportional_ceiling"] = predicted * (1 + ratio_high)
        frame["scaled_floor"] = predicted + z_low * test_scale
        frame["scaled_ceiling"] = predicted + z_high * test_scale
        rows.append(frame)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def _rates(frame: pd.DataFrame, method: str) -> dict[str, float]:
    floor, ceiling = frame[f"{method}_floor"], frame[f"{method}_ceiling"]
    below = (frame["actual"] < floor).mean() * 100
    above = (frame["actual"] > ceiling).mean() * 100
    return {"below": below, "above": above, "coverage": 100 - below - above}


def evaluate_position(rows: pd.DataFrame) -> dict[str, Any]:
    """Coverage overall, by transition, and by predicted-level tercile."""
    tercile = pd.qcut(rows["pred"], LEVEL_BINS, labels=False, duplicates="drop")
    residual = rows["actual"] - rows["pred"]
    low_std = residual[tercile == tercile.min()].std()
    high_std = residual[tercile == tercile.max()].std()
    out: dict[str, Any] = {
        "n": len(rows),
        "spread_corr": float(residual.abs().rank().corr(rows["pred"].rank())),
        "spread_ratio": float(high_std / low_std) if low_std else float("nan"),
    }
    for method in METHODS:
        rates = _rates(rows, method)
        by_fold = [
            _rates(group, method)["coverage"] for _, group in rows.groupby("transition")
        ]
        by_level = [
            _rates(rows[tercile == level], method)["coverage"]
            for level in sorted(tercile.unique())
        ]
        calibrated = (
            abs(rates["coverage"] - NOMINAL) <= COVERAGE_TOLERANCE
            and abs(rates["below"] - NOMINAL_TAIL) <= COVERAGE_TOLERANCE
            and abs(rates["above"] - NOMINAL_TAIL) <= COVERAGE_TOLERANCE
            and all(abs(c - NOMINAL) <= COVERAGE_TOLERANCE for c in by_level)
        )
        out[method] = {
            **rates,
            "fold_min": min(by_fold),
            "fold_max": max(by_fold),
            "level_coverage": by_level,
            "calibrated": calibrated,
        }
    return out


def _summary_row(position: str, method: str, result: dict[str, Any]) -> dict[str, Any]:
    stats = result[method]
    return {
        "position": position,
        "method": method,
        "n": result["n"],
        "coverage": round(stats["coverage"], 1),
        "below": round(stats["below"], 1),
        "above": round(stats["above"], 1),
        "fold_range": f"{stats['fold_min']:.0f}-{stats['fold_max']:.0f}",
        "by_level": " / ".join(f"{c:.0f}" for c in stats["level_coverage"]),
        "spread_corr": round(result["spread_corr"], 2),
        "spread_ratio": round(result["spread_ratio"], 2),
        "calibrated": stats["calibrated"],
    }


def run_band_experiment(scores: pd.DataFrame, seasons: list[str]) -> pd.DataFrame:
    table = []
    for position in POSITIONS:
        pairs = collect_score_transition_pairs(scores, position, seasons)
        rows = band_rows(pairs, position) if not pairs.empty else pd.DataFrame()
        if rows.empty:
            continue
        result = evaluate_position(rows)
        table.extend(_summary_row(position, method, result) for method in METHODS)
    return pd.DataFrame(table)


def main() -> None:
    scores, meta = load_production_scores()
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print(run_band_experiment(scores, meta["seasons"]).to_string(index=False))


if __name__ == "__main__":
    main()
