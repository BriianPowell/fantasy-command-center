"""Floor/ceiling bands whose width grows with the projected level.

A constant offset over-covers low projections and under-covers high ones (see
`experiments/band_experiment.py`), and a straight-line spread over-covers the low
end. Here the
residual spread is a power law of the prediction (`a * pred^k`), and the floor and
ceiling are percentiles of residual / spread applied back at each player's own
spread.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

MIN_OBSERVATIONS = 30
FLOOR_QUANTILE = 0.2
CEILING_QUANTILE = 0.8
PREDICTION_FLOOR = 0.5
MIN_RESIDUAL = 1e-9
LEVEL_BINS = 3


@dataclass(frozen=True)
class Band:
    spread_scale: float
    spread_exponent: float
    floor_z: float
    ceiling_z: float

    def scale(self, predicted: Any) -> Any:
        level = np.maximum(predicted, PREDICTION_FLOOR)
        return self.spread_scale * level**self.spread_exponent

    def floor(self, predicted: Any) -> Any:
        return predicted + self.floor_z * self.scale(predicted)

    def ceiling(self, predicted: Any) -> Any:
        return predicted + self.ceiling_z * self.scale(predicted)


ZERO_BAND = Band(0.0, 0.0, 0.0, 0.0)


def fit_band(predicted: pd.Series, residual: pd.Series) -> Band:
    """Fit log|residual| on log(prediction); noise-free data gets a zero-width band."""
    usable = (predicted > PREDICTION_FLOOR) & (residual.abs() > MIN_RESIDUAL)
    if usable.sum() < 2 or predicted[usable].nunique() < 2:
        return ZERO_BAND

    exponent, log_scale = np.polyfit(
        np.log(predicted[usable]), np.log(residual[usable].abs()), 1
    )
    shape = Band(float(np.exp(log_scale)), float(exponent), 0.0, 0.0)
    z = residual / shape.scale(predicted.to_numpy())
    return Band(
        shape.spread_scale,
        shape.spread_exponent,
        float(z.quantile(FLOOR_QUANTILE)),
        float(z.quantile(CEILING_QUANTILE)),
    )


def fit_line(train: pd.DataFrame) -> tuple[float, float]:
    slope, intercept = np.polyfit(train["fppg"], train["fppgNext"], 1)
    return float(intercept), float(slope)


def predict(train: pd.DataFrame, frame: pd.DataFrame) -> np.ndarray:
    intercept, slope = fit_line(train)
    return intercept + slope * frame["fppg"].to_numpy()


def out_of_sample_residuals(pairs: pd.DataFrame) -> pd.DataFrame:
    """Prediction and residual per row, from fits that exclude the row's season."""
    parts = []
    for transition in sorted(pairs["transition"].unique()):
        inner_train = pairs[pairs["transition"] != transition]
        inner_test = pairs[pairs["transition"] == transition]
        if len(inner_train) < MIN_OBSERVATIONS:
            continue
        predicted = predict(inner_train, inner_test)
        parts.append(
            pd.DataFrame(
                {
                    "pred": predicted,
                    "resid": inner_test["fppgNext"].to_numpy() - predicted,
                }
            )
        )
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def held_out_folds(
    pairs: pd.DataFrame,
) -> Iterator[tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame]]:
    """Per held-out transition: (name, train, test, out-of-sample train residuals)."""
    for transition in sorted(pairs["transition"].unique()):
        train = pairs[pairs["transition"] != transition]
        test = pairs[pairs["transition"] == transition]
        if len(train) < MIN_OBSERVATIONS or test.empty:
            continue
        residuals = out_of_sample_residuals(train)
        if not residuals.empty:
            yield transition, train, test, residuals


def held_out_coverage(pairs: pd.DataFrame) -> dict[str, Any] | None:
    """Coverage of the shipped band method on seasons it was not fitted on."""
    frames = []
    for _, train, test, residuals in held_out_folds(pairs):
        band = fit_band(residuals["pred"], residuals["resid"])
        predicted = predict(train, test)
        frames.append(
            pd.DataFrame(
                {
                    "pred": predicted,
                    "actual": test["fppgNext"].to_numpy(),
                    "floor": band.floor(predicted),
                    "ceiling": band.ceiling(predicted),
                }
            )
        )
    if not frames:
        return None

    rows = pd.concat(frames, ignore_index=True)
    level = pd.qcut(rows["pred"], LEVEL_BINS, labels=False, duplicates="drop")
    return {
        "n": len(rows),
        **band_rates(rows),
        "byLevel": [
            round(band_rates(rows[level == tier])["coverage"], 1)
            for tier in sorted(level.unique())
        ],
    }


def band_rates(rows: pd.DataFrame) -> dict[str, float]:
    below = float((rows["actual"] < rows["floor"]).mean() * 100)
    above = float((rows["actual"] > rows["ceiling"]).mean() * 100)
    return {
        "below": round(below, 1),
        "above": round(above, 1),
        "coverage": round(100 - below - above, 1),
    }
