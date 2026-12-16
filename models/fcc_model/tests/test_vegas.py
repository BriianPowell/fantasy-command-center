"""Implied totals come from spread and total; the experiment separates signal."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fcc_model.artifact_schemas import ArtifactValidationError, validate_artifact
from fcc_model.experiments.vegas_experiment import (
    run_vegas_experiment,
    with_implied_totals,
)
from fcc_model.nflverse import (
    build_implied_totals_artifact,
    team_implied_totals,
)

SEASONS = ["2021", "2022", "2023", "2024", "2025"]


def _game(week, home, away, total, spread, season="2025", game_type="REG"):
    return {
        "season": season,
        "game_type": game_type,
        "week": str(week),
        "home_team": home,
        "away_team": away,
        "total_line": total,
        "spread_line": spread,
    }


def _by_team(games, seasons=("2025",)):
    records = team_implied_totals(games, list(seasons))
    return {(r["team"], r["season"]): r for r in records}


def test_positive_spread_means_the_home_team_is_favoured():
    totals = _by_team([_game(1, "AAA", "BBB", "50", "6")])

    assert totals[("AAA", "2025")]["avgImpliedTotal"] == 28.0
    assert totals[("BBB", "2025")]["avgImpliedTotal"] == 22.0


def test_average_covers_the_season_and_week1_is_the_first_game():
    totals = _by_team(
        [
            _game(2, "AAA", "CCC", "40", "0"),
            _game(1, "BBB", "AAA", "50", "10"),
        ]
    )["AAA", "2025"]

    assert totals["week1ImpliedTotal"] == 20.0
    assert totals["avgImpliedTotal"] == 20.0
    assert totals["games"] == 2


def test_playoffs_other_seasons_and_missing_lines_are_skipped():
    games = [
        _game(1, "AAA", "BBB", "50", "0"),
        _game(19, "AAA", "BBB", "60", "0", game_type="WC"),
        _game(1, "AAA", "BBB", "60", "0", season="2020"),
        _game(2, "AAA", "BBB", "", ""),
    ]

    totals = _by_team(games)

    assert totals[("AAA", "2025")]["games"] == 1
    assert ("AAA", "2020") not in totals


def test_nflverse_team_codes_match_fantasypros():
    totals = _by_team([_game(1, "JAX", "LA", "44", "0")])

    assert {team for team, _ in totals} == {"JAC", "LAR"}


def test_artifact_validates_and_rejects_a_bad_record():
    artifact = build_implied_totals_artifact(
        [_game(1, "AAA", "BBB", "50", "0")], ["2025"]
    )

    assert validate_artifact("team_implied_totals.json", artifact) is not None
    artifact["records"][0]["games"] = 0
    with pytest.raises(ArtifactValidationError):
        validate_artifact("team_implied_totals.json", artifact)


def _table(signal_effect: float, seed: int = 0):
    """Next-season points = 2 + 0.7 * points + effect * (next-season week-1 total)."""
    rng = np.random.default_rng(seed)
    rows = []
    totals = [
        {
            "team": f"T{team}",
            "season": season,
            "avgImpliedTotal": float(rng.uniform(17, 28)),
            "week1ImpliedTotal": float(rng.uniform(17, 28)),
        }
        for season in SEASONS
        for team in range(20)
    ]
    lookup = {(t["team"], t["season"]): t for t in totals}
    for i in range(200):
        team = f"T{i % 20}"
        points = rng.uniform(6, 20)
        for index, season in enumerate(SEASONS):
            following = SEASONS[min(index + 1, len(SEASONS) - 1)]
            rows.append(
                {
                    "playerName": f"P{i}",
                    "season": season,
                    "position": "QB",
                    "team": team,
                    "qualified": True,
                    "fppg": float(points),
                    "productionScore": 50.0,
                    "td_ppg": 0.0,
                    "opp_pg": 0.0,
                }
            )
            points = (
                2
                + 0.7 * points
                + signal_effect * (lookup[team, following]["week1ImpliedTotal"] - 22)
                + rng.normal(0, 1.0)
            )
    return with_implied_totals(pd.DataFrame(rows), totals)


def test_with_implied_totals_adds_both_signals_without_changing_row_count():
    table = _table(0.0)

    assert {"implied_avg", "implied_wk1"} <= set(table.columns)
    assert len(table) == 200 * len(SEASONS)


def test_planted_next_season_signal_is_found():
    result = run_vegas_experiment(_table(0.5), SEASONS, positions=("QB",))
    week1 = result[result["signal"] == "week1"].iloc[0]

    assert week1["helps"]
    assert week1["gain_pct"] > 5


def test_no_signal_is_rejected():
    result = run_vegas_experiment(_table(0.0), SEASONS, positions=("QB",))

    assert not result["helps"].any()
