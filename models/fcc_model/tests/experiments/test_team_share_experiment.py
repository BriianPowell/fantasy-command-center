"""Team and player share features for the strategy-signal experiment."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model.experiments import team_share_experiment as exp


def _table() -> pd.DataFrame:
    rows = [
        ("1", "AAA", "2023", "WR", 10.0, 10),
        ("2", "AAA", "2023", "WR", 10.0, 10),
        ("3", "AAA", "2023", "RB", 20.0, 10),
        ("1", "AAA", "2024", "WR", 15.0, 10),
        ("2", "AAA", "2024", "WR", 5.0, 10),
        ("3", "AAA", "2025", "RB", 20.0, 10),
    ]
    return pd.DataFrame(
        rows, columns=["playerId", "team", "season", "position", "fppg", "games"]
    )


def test_shares_are_over_team_position_and_team_total():
    out = exp.add_shares(_table())
    row = out[(out["playerId"] == "1") & (out["season"] == "2023")].iloc[0]

    assert row["player_share"] == pytest.approx(0.5)
    assert row["team_pos_share"] == pytest.approx(200 / 400)


def test_share_change_needs_the_immediately_prior_season():
    out = exp.add_shares(_table()).set_index(["playerId", "season"])

    assert out.loc[("1", "2024"), "share_change"] == pytest.approx(0.75 - 0.5)
    assert pd.isna(out.loc[("1", "2023"), "share_change"])
    assert pd.isna(out.loc[("3", "2025"), "share_change"])


def test_passes_rule_scales_fold_wins_to_the_number_of_folds():
    base = {"folds": 18, "fold_wins": 14, "gain_pct": 2.0, "ci_low": 0.2}

    assert exp.passes_rule(base)
    assert not exp.passes_rule({**base, "fold_wins": 13})
    assert not exp.passes_rule({"folds": 0})
