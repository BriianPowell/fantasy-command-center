"""The history experiment must find planted structure and reject noise."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fcc_model.experiments.harness import build_pairs, compare, ols, season_table
from fcc_model.experiments.history_experiment import (
    SHIPPED,
    mean_model,
    persistence,
    pooled_two_season,
)

SEASONS = ["2021", "2022", "2023", "2024", "2025"]
PLAYERS = 160


def _table(fppg_by_season, score=lambda x: x):
    rows = []
    for season, values in zip(SEASONS, fppg_by_season, strict=True):
        for i, value in enumerate(values):
            rows.append(
                {
                    "playerName": f"P{i}",
                    "season": season,
                    "position": "WR",
                    "qualified": True,
                    "fppg": float(value),
                    "productionScore": float(score(value)),
                    "td_ppg": 0.0,
                    "opp_pg": 0.0,
                }
            )
    return pd.DataFrame(rows)


def _skill_plus_noise(noise_sd, seed=3):
    rng = np.random.default_rng(seed)
    skill = rng.normal(12, 3, PLAYERS)
    return [skill + rng.normal(0, noise_sd, PLAYERS) for _ in SEASONS]


def test_second_season_helps_when_single_seasons_are_noisy():
    table = _table(_skill_plus_noise(noise_sd=2.5))
    pairs = build_pairs(table, SEASONS, "WR", with_prev=True)
    result = compare(pairs, ols(["fppg"]), ols(["fppg", "prev_fppg"]))
    assert result["helps"] is True
    assert result["ci_low"] > 0


def test_second_season_is_rejected_when_seasons_are_independent():
    rng = np.random.default_rng(5)
    table = _table([rng.normal(12, 3, PLAYERS) for _ in SEASONS])
    pairs = build_pairs(table, SEASONS, "WR", with_prev=True)
    result = compare(pairs, ols(["fppg"]), ols(["fppg", "prev_fppg"]))
    assert result["helps"] is False


def test_raw_points_beat_a_coarse_score_transform():
    # A coarse rescaling of points (like a rank-scaled score) loses information.
    table = _table(_skill_plus_noise(noise_sd=1.0), score=lambda x: np.round(x / 6) * 6)
    pairs = build_pairs(table, SEASONS, "WR", with_prev=False)
    result = compare(pairs, SHIPPED, ols(["fppg"]))
    assert result["helps"] is True


def test_persistence_loses_to_the_mean_when_seasons_are_independent():
    rng = np.random.default_rng(11)
    table = _table([rng.normal(12, 3, PLAYERS) for _ in SEASONS])
    pairs = build_pairs(table, SEASONS, "WR", with_prev=False)
    assert compare(pairs, mean_model, persistence)["helps"] is False


def test_season_table_splits_touchdown_points_and_opportunity():
    scores = pd.DataFrame(
        [
            ("Q", "QB", "2025", 10, 12.0),
            ("R", "RB", "2025", 10, 9.0),
            ("W", "WR", "2025", 10, 8.0),
        ],
        columns=["playerName", "position", "season", "games", "fantasyPointsPerGame"],
    )
    records = [
        {
            "playerName": "Q",
            "position": "QB",
            "season": "2025",
            "passingTouchdowns": 20,
            "rushingTouchdowns": 5,
            "receivingTouchdowns": None,
            "carries": 40,
            "receivingTargets": None,
        },
        {
            "playerName": "R",
            "position": "RB",
            "season": "2025",
            "passingTouchdowns": None,
            "rushingTouchdowns": 6,
            "receivingTouchdowns": 2,
            "carries": 150,
            "receivingTargets": 30,
        },
        {
            "playerName": "W",
            "position": "WR",
            "season": "2025",
            "passingTouchdowns": None,
            "rushingTouchdowns": None,
            "receivingTouchdowns": 5,
            "carries": None,
            "receivingTargets": 80,
        },
    ]
    table = season_table(scores, records).set_index("playerName")
    assert table.loc["Q", "td_ppg"] == (4 * 20 + 6 * 5) / 10
    assert table.loc["R", "td_ppg"] == 6 * (6 + 2) / 10
    assert table.loc["W", "td_ppg"] == 6 * 5 / 10
    assert table.loc["Q", "opp_pg"] == 4.0
    assert table.loc["R", "opp_pg"] == 18.0
    assert table.loc["W", "opp_pg"] == 8.0


def test_pooled_second_season_helps_when_single_seasons_are_noisy():
    table = _table(_skill_plus_noise(noise_sd=2.5))
    result = pooled_two_season(table, SEASONS, positions=("WR",))
    assert result["helps"] is True
    assert result["ci_low"] > 0


def test_pooled_second_season_is_rejected_when_seasons_are_independent():
    rng = np.random.default_rng(5)
    table = _table([rng.normal(12, 3, PLAYERS) for _ in SEASONS])
    assert pooled_two_season(table, SEASONS, positions=("WR",))["helps"] is False
