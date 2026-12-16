"""Expected-points aggregation, joins and the pass rule."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model.experiments import xfp_experiment as exp


def _weekly(rows: list[dict]) -> pd.DataFrame:
    zeros = {f"{c}{s}": 0.0 for c in exp.STAT_COLUMNS for s in ("", "_exp")}
    return pd.DataFrame(
        [
            {
                "season": 2024,
                "full_name": "Ann Back",
                "player_id": "00-1",
                "position": "RB",
                **zeros,
                **row,
            }
            for row in rows
        ]
    )


def test_points_weights_actual_and_expected_stats_the_same_way():
    frame = _weekly(
        [
            {
                "rush_yards_gained": 100.0,
                "rush_touchdown": 1.0,
                "rush_yards_gained_exp": 80.0,
                "rush_touchdown_exp": 0.5,
            }
        ]
    )

    assert exp.points(frame).iloc[0] == pytest.approx(16.0)
    assert exp.points(frame, "_exp").iloc[0] == pytest.approx(11.0)


def test_season_expected_points_sums_weeks_and_skips_other_positions():
    frame = _weekly(
        [
            {"rush_yards_gained": 50.0, "rush_yards_gained_exp": 40.0},
            {"rush_yards_gained": 30.0, "rush_yards_gained_exp": 20.0},
            {"player_id": "00-9", "position": "P", "rush_yards_gained": 99.0},
        ]
    )

    season = exp.season_expected_points(frame)

    assert list(season["player_id"]) == ["00-1"]
    assert season.loc[0, "actual_pts"] == pytest.approx(8.0)
    assert season.loc[0, "expected_pts"] == pytest.approx(6.0)
    assert season.loc[0, "season"] == "2024"


def test_attach_xfp_by_id_and_by_name_divide_by_games():
    expected = pd.DataFrame(
        {
            "player_id": ["00-1"],
            "season": ["2024"],
            "name": ["Ann Back"],
            "position": ["RB"],
            "expected_pts": [120.0],
        }
    )
    by_id = pd.DataFrame({"playerId": ["00-1"], "season": ["2024"], "games": [10.0]})
    by_name = pd.DataFrame(
        {
            "playerName": ["Ann Back"],
            "position": ["RB"],
            "season": ["2024"],
            "games": [12.0],
        }
    )

    assert exp.attach_xfp(by_id, expected, by_id=True)["xfp_ppg"].iloc[0] == 12.0
    assert exp.attach_xfp(by_name, expected, by_id=False)["xfp_ppg"].iloc[0] == 10.0


def test_passes_rule_needs_wins_gain_and_interval_above_zero():
    base = {"folds": 4, "fold_wins": 3, "gain_pct": 2.0, "ci_low": 0.3}

    assert exp.passes_rule(base)
    assert not exp.passes_rule({**base, "fold_wins": 2})
    assert not exp.passes_rule({**base, "gain_pct": 0.5})
    assert not exp.passes_rule({**base, "ci_low": -0.1})
    assert not exp.passes_rule({"folds": 0})


def test_ship_decision_requires_both_tables():
    row = {"challenger": "a", "position": "WR", "gain_pct": 2.0, "ci_low": 1.0}
    primary = pd.DataFrame([{**row, "helps": True}])
    confirmation = pd.DataFrame([{**row, "helps": False}])

    decision = exp.ship_decision(primary, confirmation)

    assert not decision.loc[0, "ships"]
