"""Does projecting games played beat assuming a full season?

The shipped projection is points per game times `ASSUMED_GAMES` (17) for everyone, and
its floor and ceiling are the same rate band times 17, so injury risk is nowhere in the
numbers. This tests a separate availability model: predict next season's games from
this season's games, longer availability history and age, then multiply by the same
points-per-game rate.

Data. nflverse 2006-2025 (all games, including seasons under the 6-game qualification
bar, which the FantasyPros table drops). Games played is a counted fact, not a modeling
choice, so the source-swap findings do not apply. Seasons before 2021 had 16 games;
availability is games divided by season length and compared on a 17-game scale.

Sample. Players with at least 6 games in season N (the shipped qualification) who
also appear in N+1 (at least one game). Players with no stats at all in N+1 (injured
all year, retired, cut) are not in the sample; `absent_share` reports how common that
is, and a model fit here says nothing about them.

Pre-registered decision rule (written before the first run). For each position the
reference is rate x 17 and the challenger is rate x predicted games, where `rate` is
the shipped regression of next-season points per game on this season's, fit on the
training transitions only. Score: absolute error on next-season total points,
leave-one-transition-out over 19 transitions. A challenger "helps" only if it beats the
reference in at least `FOLD_SHARE` (75%) of transitions, cuts pooled MAE by at least
`MIN_GAIN_PCT` (1%), and its bootstrap 95% interval excludes zero. Games-only MAE is
reported for context.

Challengers (3 per position, 12 comparisons): `mean` (position-average availability),
`last` (this season's availability, fitted), `history` (last plus the mean availability
over up to three seasons through N), `history+age` (adds age and age squared).

`run_post_hoc` was added after seeing the first results (a flat 17 games is a weak
reference): it asks whether history beats a flat average, and whether age beats history.
Same rule, but descriptive only.

Run: `uv run python -m fcc_model.games_experiment`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from .context_experiment import _bootstrap_gain_pct
from .history_experiment import POSITIONS
from .long_history import (
    available_seasons,
    born_by_player,
    build_long_table,
    load_players_csv,
    player_profiles,
)

FULL_SEASON = 17
MIN_GAMES = 6
MIN_TRAIN = 30
FOLD_SHARE = 0.75
MIN_GAIN_PCT = 1.0
HISTORY_SEASONS = 3

GamesModel = Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]


def season_length(season: int) -> int:
    return 16 if season < 2021 else 17


def build_pairs(
    table: pd.DataFrame, position: str, born: dict[tuple[str, str], Any]
) -> tuple[pd.DataFrame, float]:
    """Season N -> N+1 rows for qualified players, plus the share absent in N+1."""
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


def _linear(columns: list[str]) -> GamesModel:
    def predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
        data = train.dropna(subset=columns)
        x = np.column_stack([np.ones(len(data))] + [data[c] for c in columns])
        beta = np.linalg.lstsq(x, data["gamesNext"].to_numpy(float), rcond=None)[0]
        xt = np.column_stack(
            [np.ones(len(test))] + [test[c].fillna(data[c].mean()) for c in columns]
        )
        return np.clip(xt @ beta, 0, FULL_SEASON)

    return predict


def _with_age_squared(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["age2"] = out["age"] ** 2
    return out


def _full_season(_train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    return np.full(len(test), float(FULL_SEASON))


def _mean_games(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    return np.full(len(test), train["gamesNext"].mean())


CHALLENGERS: tuple[tuple[str, GamesModel], ...] = (
    ("mean", _mean_games),
    ("last", _linear(["avail"])),
    ("history", _linear(["avail", "avail_hist"])),
    ("history+age", _linear(["avail", "avail_hist", "age", "age2"])),
)


def _rate_model(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    data = train[train["gamesNext"] >= MIN_GAMES]
    x = np.column_stack([np.ones(len(data)), data["fppg"]])
    beta = np.linalg.lstsq(x, data["fppgNext"].to_numpy(float), rcond=None)[0]
    return np.clip(beta[0] + beta[1] * test["fppg"].to_numpy(float), 0, None)


def compare(
    pairs: pd.DataFrame,
    challenger: GamesModel,
    reference: GamesModel = _full_season,
) -> dict[str, Any]:
    ref_total: list[np.ndarray] = []
    chal_total: list[np.ndarray] = []
    ref_games: list[np.ndarray] = []
    chal_games: list[np.ndarray] = []
    wins = 0
    for transition in sorted(pairs["transition"].unique()):
        train = pairs[pairs["transition"] != transition]
        test = pairs[pairs["transition"] == transition]
        if len(train) < MIN_TRAIN or test.empty:
            continue
        rate = _rate_model(train, test)
        games = challenger(train, test)
        ref_games_pred = reference(train, test)
        actual_games = test["gamesNext"].to_numpy(float)
        actual_total = test["fppgNext"].to_numpy(float) * actual_games
        ref = np.abs(actual_total - rate * ref_games_pred)
        chal = np.abs(actual_total - rate * games)
        ref_total.append(ref)
        chal_total.append(chal)
        ref_games.append(np.abs(actual_games - ref_games_pred))
        chal_games.append(np.abs(actual_games - games))
        wins += int(chal.mean() < ref.mean())
    folds = len(ref_total)
    result: dict[str, Any] = {"n": len(pairs), "folds": folds}
    if not folds:
        return {**result, "helps": False}
    ref_all, chal_all = np.concatenate(ref_total), np.concatenate(chal_total)
    gain, low, high = _bootstrap_gain_pct(ref_all, chal_all)
    games_ref, games_chal = np.concatenate(ref_games), np.concatenate(chal_games)
    return {
        **result,
        "games_mae_reference": round(float(games_ref.mean()), 2),
        "games_mae_model": round(float(games_chal.mean()), 2),
        "total_mae_reference": round(float(ref_all.mean()), 2),
        "total_mae_model": round(float(chal_all.mean()), 2),
        "gain_pct": round(gain, 2),
        "ci_low": round(low, 2),
        "ci_high": round(high, 2),
        "fold_wins": wins,
        "helps": passes_rule(wins, folds, gain, low),
    }


def passes_rule(wins: int, folds: int, gain: float, ci_low: float) -> bool:
    return bool(
        folds
        and wins >= int(np.ceil(FOLD_SHARE * folds))
        and gain >= MIN_GAIN_PCT
        and ci_low > 0
    )


def run(table: pd.DataFrame, born: dict[tuple[str, str], Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs, absent = build_pairs(table, position, born)
        pairs = _with_age_squared(pairs)
        for label, challenger in CHALLENGERS:
            rows.append(
                {
                    "challenger": label,
                    "position": position,
                    "absent_share": round(absent, 3),
                    **compare(pairs, challenger),
                }
            )
    return pd.DataFrame(rows)


POST_HOC: tuple[tuple[str, str, str], ...] = (
    ("history", "mean", "does history add to a flat average?"),
    ("history+age", "history", "does age add to history?"),
)


def run_post_hoc(table: pd.DataFrame, born: dict[tuple[str, str], Any]) -> pd.DataFrame:
    """Added after the first run: the 17-game reference is weak, so compare upward."""
    models = dict(CHALLENGERS)
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs, _ = build_pairs(table, position, born)
        pairs = _with_age_squared(pairs)
        for challenger, reference, question in POST_HOC:
            rows.append(
                {
                    "question": question,
                    "position": position,
                    **compare(pairs, models[challenger], models[reference]),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    seasons = available_seasons()
    table = build_long_table(seasons)
    born = born_by_player(table, player_profiles(load_players_csv()))
    with pd.option_context("display.width", 240, "display.max_columns", None):
        print(run(table, born).to_string(index=False))
        print("\nPost-hoc: incremental value")
        print(run_post_hoc(table, born).to_string(index=False))


if __name__ == "__main__":
    main()
