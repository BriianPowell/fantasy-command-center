"""Opportunity metrics use team denominators and the standard WOPR formula."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fcc_model.experiments.opportunity_experiment import (
    run_opportunity_experiment,
    with_opportunity,
)
from fcc_model.opportunity import opportunity_table

SEASONS = ["2021", "2022", "2023", "2024", "2025"]


def _row(name, position, team, **fields):
    return {
        "playerName": name,
        "position": position,
        "team": team,
        "season": "2025",
        "games": 16.0,
        **fields,
    }


def _records():
    return [
        _row("QB1", "QB", "AAA", airYards=3000.0, passAttempts=500.0),
        _row("QB2", "QB", "AAA", airYards=1000.0, passAttempts=100.0),
        _row(
            "WR1",
            "WR",
            "AAA",
            airYards=1200.0,
            targetShare=25.0,
            redZoneTargets=10.0,
            brokenTackles=6.0,
            receptions=60.0,
        ),
        _row("TE1", "TE", "AAA", redZoneTargets=10.0, receptions=40.0),
        _row(
            "RB1",
            "RB",
            "AAA",
            redZoneTargets=5.0,
            brokenTackles=20.0,
            rushAttempts=200.0,
        ),
    ]


def _metrics():
    return opportunity_table(_records()).set_index("playerName")


def test_air_share_uses_the_teams_quarterback_air_yards():
    assert _metrics().loc["WR1", "air_share"] == pytest.approx(1200 / 4000)


def test_wopr_is_weighted_target_and_air_share():
    expected = 1.5 * 0.25 + 0.7 * (1200 / 4000)
    assert _metrics().loc["WR1", "wopr"] == pytest.approx(expected)


def test_red_zone_share_is_of_all_team_receiving_red_zone_targets():
    metrics = _metrics()

    assert metrics.loc["WR1", "rz_share"] == pytest.approx(10 / 25)
    assert metrics.loc["RB1", "rz_share"] == pytest.approx(5 / 25)


def test_broken_tackle_rate_uses_touches_by_position():
    metrics = _metrics()

    assert metrics.loc["WR1", "brk_rate"] == pytest.approx(6 / 60)
    assert metrics.loc["RB1", "brk_rate"] == pytest.approx(20 / 200)


def test_quarterback_metrics_are_per_attempt_and_per_game():
    records = _records()
    records[0].update(deepPasses20=50.0, redZoneAttempts=64.0)
    metrics = opportunity_table(records).set_index("playerName")

    assert metrics.loc["QB1", "air_per_att"] == pytest.approx(6.0)
    assert metrics.loc["QB1", "deep_rate"] == pytest.approx(0.1)
    assert metrics.loc["QB1", "rz_att_pg"] == pytest.approx(4.0)
    assert np.isnan(metrics.loc["QB1", "wopr"])


def test_shares_are_clipped_when_a_traded_player_exceeds_team_totals():
    records = _records()
    records[2]["airYards"] = 9000.0

    assert opportunity_table(records).set_index("playerName").loc[
        "WR1", "air_share"
    ] == pytest.approx(1.0)


def _history(effect: float, seed: int = 0):
    """Next-season points = 2 + 0.7 * points + effect * wopr + noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(160):
        points = rng.uniform(6, 20)
        for season in SEASONS:
            wopr_like = rng.uniform(0.1, 0.9)
            rows.append(
                {
                    "playerName": f"P{i}",
                    "season": season,
                    "position": "WR",
                    "team": "AAA",
                    "qualified": True,
                    "fppg": float(points),
                    "productionScore": 50.0,
                    "td_ppg": 0.0,
                    "opp_pg": 0.0,
                    "wopr": float(wopr_like),
                }
            )
            points = 2 + 0.7 * points + effect * wopr_like + rng.normal(0, 1.0)
    return pd.DataFrame(rows)


def test_planted_opportunity_signal_is_found():
    table = _history(4.0)
    specs = (("WR", "wopr", ("wopr",)),)
    result = run_opportunity_experiment(table, SEASONS, specs).iloc[0]

    assert result["helps"]
    assert result["gain_pct"] > 5


def test_irrelevant_metric_is_rejected():
    table = _history(0.0)
    specs = (("WR", "wopr", ("wopr",)),)

    assert not run_opportunity_experiment(table, SEASONS, specs).iloc[0]["helps"]


def test_with_opportunity_keeps_one_row_per_player_season():
    table = pd.DataFrame(
        {"playerName": ["WR1"], "season": ["2025"], "position": ["WR"]}
    )
    joined = with_opportunity(table, opportunity_table(_records()))

    assert len(joined) == 1
    assert joined.iloc[0]["wopr"] > 0
