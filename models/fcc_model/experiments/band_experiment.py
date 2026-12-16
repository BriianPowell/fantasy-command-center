"""Do floor/ceiling bands cover what they claim on unseen seasons?

The original projection added one constant offset (the 20th and 80th percentile of
out-of-fold residuals) to every player's points per game, so the band should hold
the next-season result about 60% of the time, 20% below the floor and 20% above
the ceiling. This module checks that honestly: for each held-out transition the
offsets are re-estimated from the other transitions only (with an inner
leave-one-transition-out so residuals are out-of-sample), then coverage is
measured on the held-out season.

It also asks whether spread grows with projected level, which a constant offset
cannot represent, by comparing against a proportional band (offsets are
percentiles of residual / prediction).

`linear` (spread is a straight line in the prediction) and `scaled` were added after
seeing that neither of those fits; they are post-hoc diagnostics, not pre-registered
tests. `linear` over-covered the lowest projection third at RB and TE, so the shipped
method (`bands.py`, reported here as `scaled`) models spread as a power law of the
prediction, `a * pred^k`, and takes offsets as percentiles of residual / spread.

Pre-registered rule, fixed before looking at results. A method is "calibrated"
at a position only if ALL of:

- pooled coverage is within `COVERAGE_TOLERANCE` points of the nominal 60%,
- pooled below-floor and above-ceiling rates are each within the tolerance of 20%,
- coverage in each predicted-level tercile is within the tolerance of 60%.

Run: `uv run python -m fcc_model.experiments.band_experiment`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..bands import (
    CEILING_QUANTILE,
    FLOOR_QUANTILE,
    LEVEL_BINS,
    fit_band,
    held_out_folds,
    predict,
)
from ..io import load_production_scores
from ..transitions import collect_score_transition_pairs

POSITIONS = ("QB", "RB", "WR", "TE")
METHODS = ("constant", "proportional", "linear", "scaled")
NOMINAL = 100 * (CEILING_QUANTILE - FLOOR_QUANTILE)
NOMINAL_TAIL = 100 * FLOOR_QUANTILE
COVERAGE_TOLERANCE = 10.0


def _linear_band(residuals: pd.DataFrame, predicted: np.ndarray):
    """The first scaled attempt: spread is a straight line in the prediction."""
    slope, intercept = np.polyfit(residuals["pred"], residuals["resid"].abs(), 1)
    floor = float(residuals["resid"].abs().mean()) * 0.25

    def scale(pred):
        return np.maximum(intercept + slope * pred, floor)

    z = residuals["resid"] / scale(residuals["pred"].to_numpy())
    z_low, z_high = z.quantile(FLOOR_QUANTILE), z.quantile(CEILING_QUANTILE)
    return predicted + z_low * scale(predicted), predicted + z_high * scale(predicted)


def band_rows(pairs: pd.DataFrame, position: str) -> pd.DataFrame:
    """Held-out rows with the floor/ceiling each method would have shipped."""
    rows = []
    for transition, train, test, residuals in held_out_folds(pairs):
        low = float(residuals["resid"].quantile(FLOOR_QUANTILE))
        high = float(residuals["resid"].quantile(CEILING_QUANTILE))
        positive = residuals[residuals["pred"] > 0]
        ratio = positive["resid"] / positive["pred"]
        ratio_low = float(ratio.quantile(FLOOR_QUANTILE))
        ratio_high = float(ratio.quantile(CEILING_QUANTILE))
        band = fit_band(residuals["pred"], residuals["resid"])

        predicted = predict(train, test)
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
        frame["scaled_floor"] = band.floor(predicted)
        frame["scaled_ceiling"] = band.ceiling(predicted)
        frame["linear_floor"], frame["linear_ceiling"] = _linear_band(
            residuals, predicted
        )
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
