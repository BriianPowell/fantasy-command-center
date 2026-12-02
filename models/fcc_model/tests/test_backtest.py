"""Backtest rows must be out-of-sample and labelled against the band."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fcc_model.backtest import OUTCOMES, backtest_transition, summarize

SEASONS = ["2021", "2022", "2023", "2024"]


def _scores() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    rows = []
    for index in range(80):
        base = rng.uniform(6, 22)
        for offset, season in enumerate(SEASONS):
            rows.append(
                {
                    "season": season,
                    "position": "WR",
                    "playerName": f"Player {index}",
                    "team": "AAA",
                    "qualified": True,
                    "productionScore": 50.0,
                    "fantasyPointsPerGame": base * 0.8
                    + 2
                    + rng.normal(0, 1 + 0.1 * base)
                    + offset * 0.0,
                }
            )
    return pd.DataFrame(rows)


def test_backtest_labels_every_player_once():
    rows = backtest_transition(_scores(), SEASONS, "2023->2024")

    assert len(rows) == 80
    assert set(rows["outcome"]) <= set(OUTCOMES)
    assert (rows["floor"] <= rows["pred"]).all()
    assert (rows["pred"] <= rows["ceiling"]).all()
    assert rows["pred"].is_monotonic_decreasing


def test_outcome_matches_the_band():
    rows = backtest_transition(_scores(), SEASONS, "2023->2024")

    below = rows[rows["outcome"] == OUTCOMES[0]]
    above = rows[rows["outcome"] == OUTCOMES[2]]

    assert (below["actual"] < below["floor"]).all()
    assert (above["actual"] > above["ceiling"]).all()


def test_unknown_transition_is_empty():
    assert backtest_transition(_scores(), SEASONS, "1999->2000").empty


def test_summary_shares_add_to_100():
    table = summarize(backtest_transition(_scores(), SEASONS, "2023->2024"))

    assert table.loc[0, "n"] == 80
    assert round(table.loc[0, list(OUTCOMES)].sum(), 0) == 100
