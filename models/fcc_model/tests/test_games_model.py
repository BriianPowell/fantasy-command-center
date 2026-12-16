"""Expected-games model: availability pairs, fit, and the exported artifact."""

from __future__ import annotations

import pandas as pd
import pytest

from fcc_model import games_model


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
    assert games_model.season_length(2020) == 16
    assert games_model.season_length(2021) == 17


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

    pairs, absent = games_model.build_pairs(table, "WR")

    ann = pairs[pairs["playerName"] == "Ann"].iloc[0]
    assert ann["transition"] == "2019->2020"
    assert ann["gamesNext"] == pytest.approx(8 / 16 * 17)
    assert ann["avail"] == pytest.approx(1.0)
    # Five qualified player-seasons (Ann 2019 and 2020, Ben 2020 and 2021, Cal 2020);
    # only Ann 2019 and Ben 2020 have a following season.
    assert len(pairs) == 2
    assert absent == pytest.approx(1 - 2 / 5)


def test_fit_line_recovers_intercept_and_slope():
    pairs = pd.DataFrame({"avail": [0.5, 0.75, 1.0], "gamesNext": [8.0, 11.0, 14.0]})

    intercept, slope = games_model.fit_line(pairs)

    assert intercept == pytest.approx(2.0)
    assert slope == pytest.approx(12.0)


def test_expected_games_is_clipped_to_the_season():
    assert games_model.expected_games(2.0, 12.0, 1.0) == 14.0
    assert games_model.expected_games(10.0, 12.0, 1.0) == 17.0
    assert games_model.expected_games(-5.0, 1.0, 0.0) == 0.0


def test_fit_games_model_marks_a_useful_model_trusted():
    rows = []
    for season in range(2010, 2022):
        for i in range(40):
            games = 8 + (i % 9)
            rows.append((f"P{i}", season, games))
    table = _table(rows)

    positions = games_model.fit_games_model(
        table.assign(position="WR").pipe(
            lambda t: pd.concat([t.assign(position=p) for p in games_model.POSITIONS])
        )
    )

    wr = positions["WR"]
    assert wr["n"] > 0
    assert wr["cvMaeGames"] < wr["cvMaeFullSeason"]
    assert wr["trusted"]
