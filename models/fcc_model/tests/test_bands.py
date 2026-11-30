"""Scaled bands must widen with the prediction and cover held-out seasons."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fcc_model.bands import (
    PREDICTION_FLOOR,
    ZERO_BAND,
    Band,
    fit_band,
    held_out_coverage,
)


def _heteroscedastic(seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    for transition in ["2021->2022", "2022->2023", "2023->2024", "2024->2025"]:
        x = rng.uniform(4, 24, 150)
        noise = rng.normal(0, 1, 150) * (1.0 + 0.4 * x)
        frames.append(
            pd.DataFrame(
                {"transition": transition, "fppg": x, "fppgNext": 2 + 0.7 * x + noise}
            )
        )
    return pd.concat(frames, ignore_index=True)


def test_band_widens_with_the_prediction():
    band = Band(0.5, 1.0, -1.0, 1.0)

    low = band.ceiling(4.0) - band.floor(4.0)
    high = band.ceiling(20.0) - band.floor(20.0)

    assert high > low


def test_scale_stops_shrinking_below_the_prediction_floor():
    band = Band(0.5, 1.5, -1.0, 1.0)

    assert band.scale(0.0) == band.scale(PREDICTION_FLOOR)
    assert band.scale(-3.0) == band.scale(PREDICTION_FLOOR)


def test_fit_band_recovers_spread_that_grows_with_level():
    pairs = _heteroscedastic()
    pred = 2 + 0.7 * pairs["fppg"]
    band = fit_band(pred, pairs["fppgNext"] - pred)

    assert band.spread_exponent > 0
    assert band.floor_z < 0 < band.ceiling_z


def test_held_out_coverage_is_near_nominal_across_levels():
    coverage = held_out_coverage(_heteroscedastic())

    assert coverage is not None
    assert abs(coverage["coverage"] - 60) < 7
    assert all(abs(level - 60) < 12 for level in coverage["byLevel"])


def test_held_out_coverage_is_none_without_enough_history():
    pairs = _heteroscedastic().head(10)

    assert held_out_coverage(pairs) is None


def test_noise_free_residuals_give_a_zero_width_band():
    pred = pd.Series(np.linspace(5, 20, 50))

    assert fit_band(pred, pd.Series(np.zeros(50))) == ZERO_BAND
