"""The age experiment must find planted age structure and reject noise."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from fcc_model.experiments.age_experiment import add_age, run_age_experiment

SEASONS = ["2021", "2022", "2023", "2024", "2025"]
PLAYERS = 160


def _fixture(age_effect: float, seed: int = 0):
    """Next-season points = 2 + 0.8 * this season + age_effect * (26 - age) + noise."""
    rng = np.random.default_rng(seed)
    birth_year = rng.integers(1990, 2000, PLAYERS)
    born = {(f"P{i}", "WR"): date(int(year), 3, 1) for i, year in enumerate(birth_year)}
    rows = []
    for i in range(PLAYERS):
        points = rng.uniform(6, 20)
        for season in SEASONS:
            rows.append(
                {
                    "playerName": f"P{i}",
                    "season": season,
                    "position": "WR",
                    "qualified": True,
                    "fppg": float(points),
                    "productionScore": 50.0,
                    "td_ppg": 0.0,
                    "opp_pg": 0.0,
                }
            )
            age = int(season) - int(birth_year[i])
            points = 2 + 0.8 * points + age_effect * (26 - age) + rng.normal(0, 1.0)
    return pd.DataFrame(rows), born


def test_age_columns_are_centred_and_unknown_birth_dates_dropped():
    pairs = pd.DataFrame(
        {
            "transition": ["2021->2022", "2021->2022"],
            "playerName": ["Known", "Unknown"],
            "fppg": [10.0, 10.0],
            "fppgNext": [10.0, 10.0],
        }
    )
    out = add_age(pairs, "WR", {("Known", "WR"): date(1995, 9, 1)})

    assert list(out["playerName"]) == ["Known"]
    assert abs(out.iloc[0]["age"] - (26.0 - 26.0)) < 0.1
    assert out.iloc[0]["past_cliff"] == 0.0


def test_noise_only_age_does_not_help():
    table, born = _fixture(0.0)
    result = run_age_experiment(table, SEASONS, born, positions=("WR",))

    assert not result["helps"].any()


def test_planted_age_effect_is_found():
    table, born = _fixture(0.5)
    result = run_age_experiment(table, SEASONS, born, positions=("WR",))
    linear = result[result["question"] == "age_linear"].iloc[0]

    assert linear["gain_pct"] > 5
    assert linear["helps"]
