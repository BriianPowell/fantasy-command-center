"""Expected games played, fitted on nflverse and applied to the FantasyPros cohort.

The shipped projection used to be points per game times 17 for everyone. Players miss
games, and the average qualified player plays about 13-15 of 17, so every total was
too high and the error was larger for injury-prone positions (see
`experiments/games_experiment.py` and `experiments/results/games.md`: 14-23% less error
on total points with a games model).

The model is one regression per position: next season's games (on a 17-game scale)
against this season's availability, `games / season length`. Only that one feature is
used, because it is all the FantasyPros table carries at projection time; adding a
longer availability history or age improved the experiment by about 0-3% more.

It is fitted on nflverse, not FantasyPros, because the FantasyPros table drops any
player under 6 games and so cannot see who lost a season to injury. Games played is a
counted fact, so the source-swap findings do not apply. Players with no stats at all
in the following season are not in the sample; true bust risk is higher than fitted.

`fcc games-model` writes `data/model/games_model.json`; `fcc projections` uses it when
it exists and falls back to the flat 17 when it does not.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from .long_history import available_seasons, build_long_table

FULL_SEASON = 17
MIN_GAMES = 6
MIN_TRAIN = 30
HISTORY_SEASONS = 3
POSITIONS = ("QB", "RB", "WR", "TE")


def season_length(season: int) -> int:
    return 16 if season < 2021 else 17


def build_pairs(
    table: pd.DataFrame, position: str, born: dict[tuple[str, str], Any] | None = None
) -> tuple[pd.DataFrame, float]:
    """Season N -> N+1 rows for qualified players, plus the share absent in N+1."""
    born = born or {}
    rows = table[table["position"] == position].copy()
    rows["year"] = rows["season"].astype(int)
    rows["avail"] = rows["games"] / rows["year"].map(season_length)
    by_player = {name: g.set_index("year") for name, g in rows.groupby("playerName")}
    out: list[dict[str, Any]] = []
    qualified = 0
    for name, history in by_player.items():
        for year in history.index:
            now = history.loc[year]
            if now["games"] < MIN_GAMES:
                continue
            qualified += 1
            if year + 1 not in history.index:
                continue
            following = history.loc[year + 1]
            window = history.loc[
                [y for y in history.index if year - HISTORY_SEASONS < y <= year]
            ]
            born_on = born.get((name, position))
            out.append(
                {
                    "transition": f"{year}->{year + 1}",
                    "playerName": name,
                    "fppg": float(now["fppg"]),
                    "avail": float(now["avail"]),
                    "avail_hist": float(window["avail"].mean()),
                    "age": float(year + 1 - born_on.year) if born_on else np.nan,
                    "gamesNext": float(
                        following["games"] / season_length(year + 1) * FULL_SEASON
                    ),
                    "fppgNext": float(following["fppg"]),
                }
            )
    pairs = pd.DataFrame(out)
    absent = 1.0 - len(pairs) / qualified if qualified else float("nan")
    return pairs, absent


def fit_line(pairs: pd.DataFrame) -> tuple[float, float]:
    """Intercept and slope of next-season games on this season's availability."""
    x = np.column_stack([np.ones(len(pairs)), pairs["avail"].to_numpy(float)])
    beta = np.linalg.lstsq(x, pairs["gamesNext"].to_numpy(float), rcond=None)[0]
    return float(beta[0]), float(beta[1])


def expected_games(intercept: float, slope: float, availability: float) -> float:
    """Predicted games on a 17-game scale, kept inside 0..17."""
    return float(np.clip(intercept + slope * availability, 0, FULL_SEASON))


def _held_out_mae(pairs: pd.DataFrame) -> tuple[float, float, int]:
    """Leave-one-transition-out games MAE: fitted line vs a flat 17."""
    model: list[np.ndarray] = []
    flat: list[np.ndarray] = []
    for transition in sorted(pairs["transition"].unique()):
        train = pairs[pairs["transition"] != transition]
        test = pairs[pairs["transition"] == transition]
        if len(train) < MIN_TRAIN or test.empty:
            continue
        intercept, slope = fit_line(train)
        predicted = np.clip(intercept + slope * test["avail"].to_numpy(float), 0, 17)
        actual = test["gamesNext"].to_numpy(float)
        model.append(np.abs(actual - predicted))
        flat.append(np.abs(actual - FULL_SEASON))
    if not model:
        return float("nan"), float("nan"), 0
    return (
        float(np.concatenate(model).mean()),
        float(np.concatenate(flat).mean()),
        len(model),
    )


def fit_games_model(table: pd.DataFrame) -> dict[str, Any]:
    """Per-position fit and held-out check from an nflverse season table."""
    positions: dict[str, Any] = {}
    for position in POSITIONS:
        pairs, absent = build_pairs(table, position)
        intercept, slope = fit_line(pairs)
        model_mae, flat_mae, folds = _held_out_mae(pairs)
        positions[position] = {
            "n": len(pairs),
            "intercept": round(intercept, 4),
            "slope": round(slope, 4),
            "folds": folds,
            "cvMaeGames": round(model_mae, 3),
            "cvMaeFullSeason": round(flat_mae, 3),
            "absentShare": round(absent, 3),
            "trusted": bool(folds and model_mae < flat_mae),
        }
    return positions


def build_games_model_artifact(
    seasons: list[int] | None = None, *, generated_at: str | None = None
) -> dict[str, Any]:
    seasons = seasons or available_seasons()
    table = build_long_table(seasons)
    return {
        "generatedAt": generated_at or datetime.now(UTC).isoformat(),
        "seasons": [str(season) for season in seasons],
        "fullSeason": FULL_SEASON,
        "source": "nflverse/nflverse-data stats_player (regular season)",
        "positions": fit_games_model(table),
    }
