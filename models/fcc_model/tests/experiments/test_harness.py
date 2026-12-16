"""Shared experiment machinery: regression helper, bootstrap and fold scoring."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fcc_model.experiments.harness import bootstrap_gain_pct, compare, ols


def _pairs(noise_sd: float, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for transition in ("a", "b", "c", "d"):
        fppg = rng.uniform(5, 20, 60)
        other = rng.normal(0, 1, 60)
        rows.append(
            pd.DataFrame(
                {
                    "transition": transition,
                    "fppg": fppg,
                    "other": other,
                    "fppgNext": 0.8 * fppg + 2 * other + rng.normal(0, noise_sd, 60),
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def test_ols_recovers_a_linear_relationship():
    frame = pd.DataFrame(
        {"fppg": [1.0, 2.0, 3.0, 4.0], "fppgNext": [3.0, 5.0, 7.0, 9.0]}
    )

    predicted = ols(["fppg"])(frame, frame)

    assert predicted == pytest.approx([3.0, 5.0, 7.0, 9.0])


def test_bootstrap_gain_is_positive_and_bracketed_for_a_real_improvement():
    rng = np.random.default_rng(0)
    reference = rng.uniform(2, 4, 500)
    challenger = reference * 0.8

    gain, low, high = bootstrap_gain_pct(reference, challenger)

    assert gain == pytest.approx(20.0, abs=0.01)
    assert low <= gain <= high
    assert low > 0


def test_compare_detects_a_planted_feature_and_rejects_a_useless_one():
    pairs = _pairs(noise_sd=0.5)
    pairs["junk"] = np.random.default_rng(9).normal(0, 1, len(pairs))

    real = compare(pairs, ols(["fppg"]), ols(["fppg", "other"]))
    junk = compare(pairs, ols(["fppg"]), ols(["fppg", "junk"]))

    assert real["helps"]
    assert not junk["helps"]
