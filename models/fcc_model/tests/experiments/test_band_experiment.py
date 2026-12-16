"""The band experiment must flag level-dependent spread and accept constant spread."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fcc_model.experiments.band_experiment import band_rows, evaluate_position

TRANSITIONS = ["2021->2022", "2022->2023", "2023->2024", "2024->2025"]


def _pairs(noise_per_unit: float, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    for transition in TRANSITIONS:
        x = rng.uniform(4, 24, 150)
        noise = rng.normal(0, 1, 150) * (1.5 + noise_per_unit * x)
        frames.append(
            pd.DataFrame(
                {
                    "transition": transition,
                    "fppg": x,
                    "fppgNext": 2 + 0.7 * x + noise,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def test_constant_spread_is_calibrated_by_every_method():
    result = evaluate_position(band_rows(_pairs(0.0), "WR"))

    assert result["constant"]["calibrated"]
    assert abs(result["constant"]["coverage"] - 60) < 6


def test_growing_spread_breaks_the_constant_band_but_not_the_scaled_one():
    result = evaluate_position(band_rows(_pairs(0.4), "WR"))

    low, _, high = result["constant"]["level_coverage"]
    assert low > 75
    assert high < 50
    assert not result["constant"]["calibrated"]
    assert result["scaled"]["calibrated"]
    assert result["spread_ratio"] > 1.5
