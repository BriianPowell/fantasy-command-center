"""Re-run the age and second-season questions on twenty seasons of nflverse history.

The FantasyPros table has five seasons, so the age test was underpowered at RB and a
second season could not be tested cleanly. Here the same question is asked of 2006-2025
(19 transitions). Same pre-registered rule as `history_experiment`: the challenger must
beat the reference in at least (folds - 1) held-out transitions, gain at least 1% MAE,
and its bootstrap 95% interval must exclude zero.

Reference everywhere is the shipped form: next-season points per game regressed on this
season's points per game, fit per position.

Also checks that nflverse standard points per game agree with the FantasyPros numbers
the shipped model uses, over the seasons both cover; if they did not, results here
would not transfer.

Run: `uv run python -m fcc_model.experiments.long_history_experiment`.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from ..io import load_production_scores
from ..long_history import (
    available_seasons,
    born_by_player,
    build_long_table,
    load_players_csv,
    player_profiles,
)
from .age_experiment import COMPARISONS as AGE_COMPARISONS
from .age_experiment import add_age
from .harness import POSITIONS, build_pairs, compare, ols

REFERENCE = ols(["fppg"])
SECOND_SEASON = ols(["fppg", "prev_fppg"])


def agreement_with_fantasypros(long_table: pd.DataFrame) -> pd.DataFrame:
    """Per season: nflverse standard points/game against the FantasyPros fppg."""
    scores, _ = load_production_scores()
    fp = scores[scores["qualified"].astype(bool)][
        ["playerName", "season", "position", "fantasyPointsPerGame"]
    ].rename(columns={"fantasyPointsPerGame": "fp"})
    long_view = long_table.assign(playerName=long_table["name"])[
        ["playerName", "season", "position", "fppg"]
    ]
    joined = fp.merge(long_view, on=["playerName", "season", "position"])
    rows = []
    for season, group in joined.groupby("season"):
        rows.append(
            {
                "season": season,
                "matched": len(group),
                "of": int((fp["season"] == season).sum()),
                "corr": round(float(group["fp"].corr(group["fppg"])), 4),
                "mean_diff": round(float((group["fppg"] - group["fp"]).mean()), 3),
                "max_abs_diff": round(
                    float((group["fppg"] - group["fp"]).abs().max()), 2
                ),
            }
        )
    return pd.DataFrame(rows)


def run(table: pd.DataFrame, seasons: list[str], born: dict) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        plain = build_pairs(table, seasons, position, with_prev=False)
        with_prev = build_pairs(table, seasons, position, with_prev=True)
        aged = add_age(plain, position, born)
        rows.append(
            {
                "question": "second_season",
                "position": position,
                **compare(with_prev, REFERENCE, SECOND_SEASON),
            }
        )
        for label, columns in AGE_COMPARISONS:
            rows.append(
                {
                    "question": label,
                    "position": position,
                    **compare(aged, REFERENCE, ols(columns)),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    seasons = available_seasons()
    table = build_long_table(seasons)
    labels = [str(season) for season in seasons]
    profiles = player_profiles(load_players_csv())
    born = born_by_player(table, profiles)
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print("nflverse vs FantasyPros points per game")
        print(agreement_with_fantasypros(table).to_string(index=False))
        print(f"\n{len(table)} player-seasons, {len(labels)} seasons")
        print(run(table, labels, born).to_string(index=False))


if __name__ == "__main__":
    main()
