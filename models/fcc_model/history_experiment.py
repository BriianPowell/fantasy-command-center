"""Does a better use of a player's history beat the shipped one-season projection?

The shipped projection regresses next-season points per game on the current season's
`productionScore` and is only validated against a predict-the-average baseline. This
module asks four questions on the same footing (leave-one-transition-out
cross-validation, pooled-error bootstrap):

1. `persistence_vs_mean`: does "next year = this year" even beat the average?
2. `shipped_vs_persistence`: does the fitted projection beat plain persistence?
3. `two_season_vs_shipped` / `avg2_vs_shipped`: does a second season of history help?
   (Only players with three consecutive qualified seasons, so fewer folds.)
4. `td_split_vs_shipped` / `opportunity_vs_shipped` / `td_and_opportunity_vs_shipped`:
   do touchdown rate (which tends to regress) and opportunity (carries, targets) add
   information beyond total points per game?

Pre-registered decision rule (fixed before looking at results). A challenger "helps"
only if ALL of:

- it beats the reference in at least (folds - 1) held-out transitions,
- the pooled MAE reduction is at least `MIN_GAIN_PCT` percent, and
- the bootstrap 95% interval of that reduction excludes zero.

There are 32 pre-registered comparisons (8 questions x 4 positions); a lone pass at
one position is suggestive, not conclusive.

`POST_HOC_COMPARISONS` were added after seeing the first results, to explain a
surprise (the fitted projection losing to plain persistence at RB/WR/TE while
`productionScore` correlates only ~0.92-0.95 with points per game). They use the same
rule but are diagnostics, not pre-registered tests.

Run: `uv run python -m fcc_model.history_experiment`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from .context_experiment import _bootstrap_gain_pct, _design, _fit
from .io import load_json_artifact, load_production_scores

POSITIONS = ("QB", "RB", "WR", "TE")
MIN_TRAIN = 30
MIN_GAIN_PCT = 1.0

Predictor = Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]


def season_table(scores: pd.DataFrame, records: list[dict[str, Any]]) -> pd.DataFrame:
    """Score rows plus touchdown rate and opportunity per game (one-to-one join)."""
    history = pd.DataFrame(records)[
        [
            "playerName",
            "season",
            "position",
            "passingTouchdowns",
            "rushingTouchdowns",
            "receivingTouchdowns",
            "carries",
            "receivingTargets",
        ]
    ]
    table = scores.merge(
        history, on=["playerName", "season", "position"], validate="one_to_one"
    )
    games = table["games"].astype(float)
    td_points = (
        4 * table["passingTouchdowns"].fillna(0)
        + 6 * table["rushingTouchdowns"].fillna(0)
        + 6 * table["receivingTouchdowns"].fillna(0)
    )
    table["fppg"] = table["fantasyPointsPerGame"].astype(float)
    table["td_ppg"] = td_points / games
    opportunity = {
        "QB": table["carries"],
        "RB": table["carries"] + table["receivingTargets"],
        "WR": table["receivingTargets"],
        "TE": table["receivingTargets"],
    }
    table["opp_pg"] = np.nan
    for position, per_season in opportunity.items():
        mask = table["position"] == position
        table.loc[mask, "opp_pg"] = (per_season / games)[mask]
    return table


def build_pairs(
    table: pd.DataFrame,
    seasons: list[str],
    position: str,
    *,
    with_prev: bool,
    extra: tuple[str, ...] = (),
    next_extra: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Season N -> N+1 pairs; with `with_prev`, only players also qualified in N-1."""
    qualified = (
        table[(table["position"] == position) & table["qualified"].astype(bool)]
        .drop_duplicates(["playerName", "season"])
        .set_index(["playerName", "season"])
    )
    ordered = sorted(set(seasons))
    rows: list[dict[str, Any]] = []
    for i in range(len(ordered) - 1):
        current, following = ordered[i], ordered[i + 1]
        previous = ordered[i - 1] if i else None
        if with_prev and previous is None:
            continue
        for name in qualified.xs(current, level="season").index:
            if (name, following) not in qualified.index:
                continue
            if with_prev and (name, previous) not in qualified.index:
                continue
            now = qualified.loc[(name, current)]
            row: dict[str, Any] = {
                "transition": f"{current}->{following}",
                "playerName": name,
                "productionScore": float(now["productionScore"]),
                "fppg": float(now["fppg"]),
                "td_ppg": float(now["td_ppg"]),
                "opp_pg": float(now["opp_pg"]),
                "fppgNext": float(qualified.loc[(name, following)]["fppg"]),
                **{column: float(now[column]) for column in extra},
                **{
                    f"next_{column}": float(qualified.loc[(name, following)][column])
                    for column in next_extra
                },
            }
            if with_prev:
                before = qualified.loc[(name, previous)]
                row["prev_productionScore"] = float(before["productionScore"])
                row["prev_fppg"] = float(before["fppg"])
            rows.append(row)
    return pd.DataFrame(rows).dropna()


def ols(columns: list[str]) -> Predictor:
    def predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
        return _design(test, columns) @ _fit(train, columns)

    return predict


def mean_model(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    return np.full(len(test), train["fppgNext"].mean())


def persistence(_train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    return test["fppg"].to_numpy(float)


def average_two(_train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    return ((test["fppg"] + test["prev_fppg"]) / 2).to_numpy(float)


SHIPPED = ols(["productionScore"])

# (label, needs N-1, reference, challenger): gain > 0 means challenger is better.
COMPARISONS: tuple[tuple[str, bool, Predictor, Predictor], ...] = (
    ("persistence_vs_mean", False, mean_model, persistence),
    ("shipped_vs_persistence", False, persistence, SHIPPED),
    ("shipped_vs_mean", False, mean_model, SHIPPED),
    (
        "two_season_vs_shipped",
        True,
        SHIPPED,
        ols(["productionScore", "prev_productionScore"]),
    ),
    ("avg2_vs_shipped", True, SHIPPED, average_two),
    ("td_split_vs_shipped", False, SHIPPED, ols(["productionScore", "td_ppg"])),
    ("opportunity_vs_shipped", False, SHIPPED, ols(["productionScore", "opp_pg"])),
    (
        "td_and_opportunity_vs_shipped",
        False,
        SHIPPED,
        ols(["productionScore", "td_ppg", "opp_pg"]),
    ),
)


# Added after the first run: raw points per game instead of the rank-scaled score.
POST_HOC_COMPARISONS: tuple[tuple[str, bool, Predictor, Predictor], ...] = (
    ("raw_fppg_vs_shipped", False, SHIPPED, ols(["fppg"])),
    ("raw_fppg_vs_persistence", False, persistence, ols(["fppg"])),
    ("opportunity_over_raw_fppg", False, ols(["fppg"]), ols(["fppg", "opp_pg"])),
    (
        "raw_two_season_vs_raw_fppg",
        True,
        ols(["fppg"]),
        ols(["fppg", "prev_fppg"]),
    ),
)


def compare(
    pairs: pd.DataFrame, reference: Predictor, challenger: Predictor
) -> dict[str, Any]:
    ref_err: list[np.ndarray] = []
    chal_err: list[np.ndarray] = []
    wins = 0
    transitions = sorted(pairs["transition"].unique()) if len(pairs) else []
    for transition in transitions:
        train = pairs[pairs["transition"] != transition]
        test = pairs[pairs["transition"] == transition]
        if len(train) < MIN_TRAIN or test.empty:
            continue
        actual = test["fppgNext"].to_numpy(float)
        ref = np.abs(actual - reference(train, test))
        chal = np.abs(actual - challenger(train, test))
        ref_err.append(ref)
        chal_err.append(chal)
        wins += int(chal.mean() < ref.mean())
    result: dict[str, Any] = {"n": len(pairs), "folds": len(ref_err)}
    if not ref_err:
        return {**result, "helps": False}
    ref_all = np.concatenate(ref_err)
    chal_all = np.concatenate(chal_err)
    gain, low, high = _bootstrap_gain_pct(ref_all, chal_all)
    return {
        **result,
        "mae_reference": round(float(ref_all.mean()), 3),
        "mae_challenger": round(float(chal_all.mean()), 3),
        "gain_pct": round(gain, 2),
        "ci_low": round(low, 2),
        "ci_high": round(high, 2),
        "fold_wins": wins,
        "helps": wins >= len(ref_err) - 1 and gain >= MIN_GAIN_PCT and low > 0,
    }


def run_history_experiment(
    table: pd.DataFrame,
    seasons: list[str],
    comparisons: tuple[tuple[str, bool, Predictor, Predictor], ...] = COMPARISONS,
) -> pd.DataFrame:
    rows = []
    for position in POSITIONS:
        pairs = {
            False: build_pairs(table, seasons, position, with_prev=False),
            True: build_pairs(table, seasons, position, with_prev=True),
        }
        for label, with_prev, reference, challenger in comparisons:
            rows.append(
                {
                    "question": label,
                    "position": position,
                    **compare(pairs[with_prev], reference, challenger),
                }
            )
    return pd.DataFrame(rows)


def pooled_two_season(
    table: pd.DataFrame,
    seasons: list[str],
    positions: tuple[str, ...] = POSITIONS,
) -> dict[str, Any]:
    """Post-hoc: does a fitted second season help once positions are pooled?

    Each position keeps its own fits (leave-one-transition-out, players with three
    consecutive qualified seasons). Errors are divided by that position's reference
    MAE before pooling so no position dominates, then bootstrapped together for more
    power than any single position has.
    """
    reference = ols(["fppg"])
    challenger = ols(["fppg", "prev_fppg"])
    ref_errors: list[np.ndarray] = []
    chal_errors: list[np.ndarray] = []
    for position in positions:
        pairs = build_pairs(table, seasons, position, with_prev=True)
        ref: list[np.ndarray] = []
        chal: list[np.ndarray] = []
        for transition in sorted(pairs["transition"].unique()):
            train = pairs[pairs["transition"] != transition]
            test = pairs[pairs["transition"] == transition]
            if len(train) < MIN_TRAIN or test.empty:
                continue
            actual = test["fppgNext"].to_numpy(float)
            ref.append(np.abs(actual - reference(train, test)))
            chal.append(np.abs(actual - challenger(train, test)))
        if not ref:
            continue
        ref_all, chal_all = np.concatenate(ref), np.concatenate(chal)
        scale = ref_all.mean()
        ref_errors.append(ref_all / scale)
        chal_errors.append(chal_all / scale)
    if not ref_errors:
        return {"n": 0, "helps": False}
    gain, low, high = _bootstrap_gain_pct(
        np.concatenate(ref_errors), np.concatenate(chal_errors)
    )
    return {
        "n": int(sum(len(e) for e in ref_errors)),
        "gain_pct": round(gain, 2),
        "ci_low": round(low, 2),
        "ci_high": round(high, 2),
        "helps": gain >= MIN_GAIN_PCT and low > 0,
    }


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    table = season_table(scores, records)
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print("Pre-registered comparisons")
        print(run_history_experiment(table, meta["seasons"]).to_string(index=False))
        print("\nPost-hoc diagnostics")
        post_hoc = run_history_experiment(table, meta["seasons"], POST_HOC_COMPARISONS)
        print(post_hoc.to_string(index=False))
        print("\nPooled second season (post-hoc)")
        print(pooled_two_season(table, meta["seasons"]))


if __name__ == "__main__":
    main()
