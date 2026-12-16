"""Availability pairs and the games-played pass rule."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model.experiments import games_experiment as exp


def _table(rows: list[tuple[str, int, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "playerName": name,
                "position": "WR",
                "season": str(season),
                "games": games,
                "fppg": 10.0,
            }
            for name, season, games in rows
        ]
    )


def test_season_length_changes_in_2021():
    assert exp.season_length(2020) == 16
    assert exp.season_length(2021) == 17


def test_pairs_scale_games_to_a_17_game_season_and_count_absent_players():
    table = _table(
        [
            ("Ann", 2019, 16),
            ("Ann", 2020, 8),
            ("Ben", 2020, 10),
            ("Ben", 2021, 17),
            ("Cal", 2020, 12),
            ("Dee", 2020, 3),
        ]
    )

    pairs, absent = exp.build_pairs(table, "WR", {})

    ann = pairs[pairs["playerName"] == "Ann"].iloc[0]
    assert ann["transition"] == "2019->2020"
    assert ann["gamesNext"] == pytest.approx(8 / 16 * 17)
    assert ann["avail"] == pytest.approx(1.0)
    # Five qualified player-seasons (Ann 2019 and 2020, Ben 2020 and 2021, Cal 2020);
    # only Ann 2019 and Ben 2020 have a following season.
    assert len(pairs) == 2
    assert absent == pytest.approx(1 - 2 / 5)


def test_pass_rule_needs_fold_share_gain_and_interval():
    assert exp.passes_rule(15, 19, 2.0, 0.5)
    assert not exp.passes_rule(13, 19, 2.0, 0.5)
    assert not exp.passes_rule(15, 19, 0.5, 0.5)
    assert not exp.passes_rule(15, 19, 2.0, -0.1)
    assert not exp.passes_rule(0, 0, 2.0, 0.5)
