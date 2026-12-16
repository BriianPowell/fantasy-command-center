"""nflverse long history: tidy rows, unique keys, and birth-date lookup."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from fcc_model import long_history
from fcc_model.experiments.harness import build_pairs


def _stats(season: int, rows: list[dict]) -> pd.DataFrame:
    base = {
        "season": season,
        "recent_team": "AAA",
        "games": 10,
        "fantasy_points": 100.0,
        "passing_interceptions": 0,
        "passing_tds": 0,
        "rushing_tds": 0,
        "receiving_tds": 0,
        "carries": 0,
        "targets": 0,
    }
    return pd.DataFrame([{**base, **row} for row in rows])


def test_season_rows_uses_standard_points_and_skips_other_positions():
    stats = _stats(
        2024,
        [
            {
                "player_id": "00-1",
                "player_display_name": "Ann Back",
                "position": "RB",
                "rushing_tds": 2,
                "carries": 100,
                "targets": 20,
            },
            {
                "player_id": "00-2",
                "player_display_name": "Kay Kicker",
                "position": "K",
            },
            {
                "player_id": "00-3",
                "player_display_name": "Did Notplay",
                "position": "WR",
                "games": 0,
            },
        ],
    )

    rows = long_history.season_rows(stats)

    assert list(rows["playerId"]) == ["00-1"]
    assert rows.loc[0, "fppg"] == pytest.approx(10.0)
    assert rows.loc[0, "td_ppg"] == pytest.approx(1.2)
    assert rows.loc[0, "opp_pg"] == pytest.approx(12.0)


def test_same_name_players_stay_separate(monkeypatch):
    def fake_load(season: int, *, refresh: bool = False) -> pd.DataFrame:
        return _stats(
            season,
            [
                {
                    "player_id": "00-1",
                    "player_display_name": "Mike Williams",
                    "position": "WR",
                },
                {
                    "player_id": "00-2",
                    "player_display_name": "Mike Williams",
                    "position": "WR",
                    "fantasy_points": 50.0,
                },
            ],
        )

    monkeypatch.setattr(long_history, "load_stats_csv", fake_load)

    table = long_history.build_long_table([2023, 2024])
    pairs = build_pairs(table, ["2023", "2024"], "WR", with_prev=False)

    assert table["playerName"].nunique() == 2
    assert len(pairs) == 2
    assert table["qualified"].all()
    assert (table["productionScore"] == table["fppg"]).all()


def test_games_threshold_controls_qualified(monkeypatch):
    monkeypatch.setattr(
        long_history,
        "load_stats_csv",
        lambda season, *, refresh=False: _stats(
            season,
            [
                {
                    "player_id": "00-1",
                    "player_display_name": "Part Timer",
                    "position": "TE",
                    "games": long_history.MIN_GAMES - 1,
                }
            ],
        ),
    )

    assert not long_history.build_long_table([2024])["qualified"].any()


def test_profiles_and_birth_dates():
    players = pd.DataFrame(
        {
            "gsis_id": ["00-1", "00-2", None],
            "birth_date": ["1999-03-04", None, "1990-01-01"],
            "draft_year": [2021.0, None, 2010.0],
            "rookie_season": [2021, 2022, 2010],
        }
    )

    profiles = long_history.player_profiles(players)

    assert profiles["00-1"] == {
        "born": date(1999, 3, 4),
        "draftYear": 2021,
        "rookie": 2021,
    }
    assert "born" not in profiles["00-2"]
    assert len(profiles) == 2

    table = pd.DataFrame(
        {
            "playerName": ["A|00-1", "B|00-2"],
            "position": ["RB", "RB"],
            "playerId": ["00-1", "00-2"],
        }
    )
    assert long_history.born_by_player(table, profiles) == {
        ("A|00-1", "RB"): date(1999, 3, 4)
    }


def test_interceptions_are_charged_one_point_not_two():
    stats = _stats(
        2024,
        [
            {
                "player_id": "00-9",
                "player_display_name": "Qui Terback",
                "position": "QB",
                "passing_interceptions": 10,
            }
        ],
    )

    rows = long_history.season_rows(stats)

    assert rows.loc[0, "fppg"] == pytest.approx((100.0 + 10) / 10)
