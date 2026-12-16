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

Run: `uv run python -m fcc_model.experiments.history_experiment`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..io import load_json_artifact, load_production_scores
from .harness import (
    MIN_GAIN_PCT,
    MIN_TRAIN,
    POSITIONS,
    Predictor,
    bootstrap_gain_pct,
    build_pairs,
    compare,
    ols,
    season_table,
)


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
    gain, low, high = bootstrap_gain_pct(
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
