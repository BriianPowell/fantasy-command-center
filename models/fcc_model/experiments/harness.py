"""Shared building blocks for the experiments in this folder.

Every experiment compares a reference projection with a challenger on identical
held-out season transitions and bootstraps the pooled error. This module holds that
machinery so each experiment states only its question and its decision rule:

- `season_table`, `build_pairs`: turn season rows into N -> N+1 training pairs.
- `ols`, `design`, `fit`: the shipped regression form, as a `Predictor`.
- `compare`: leave-one-transition-out scoring of reference vs challenger.
- `bootstrap_gain_pct`: pooled MAE reduction with a 95% interval.

`compare` applies the original history rule (beat the reference in at least folds - 1
transitions, gain at least `MIN_GAIN_PCT`, interval above zero). Experiments with a
different rule (for example a share of folds) recompute `helps` from the fields it
returns.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

POSITIONS = ("QB", "RB", "WR", "TE")
MIN_TRAIN = 30
MIN_GAIN_PCT = 1.0
BOOTSTRAP_DRAWS = 2000
SEED = 0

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


def design(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return np.column_stack(
        [np.ones(len(frame)), *(frame[c].to_numpy(float) for c in columns)]
    )


def fit(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(
        design(frame, columns), frame["fppgNext"].to_numpy(float), rcond=None
    )
    return beta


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
        return design(test, columns) @ fit(train, columns)

    return predict


def bootstrap_gain_pct(
    prod_err: np.ndarray, ctx_err: np.ndarray
) -> tuple[float, float, float]:
    """Pooled MAE reduction (percent) of context vs production, with 95% CI."""
    diffs = prod_err - ctx_err
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(diffs), size=(BOOTSTRAP_DRAWS, len(diffs)))
    boot = 100 * diffs[idx].mean(axis=1) / prod_err.mean()
    return (
        float(100 * diffs.mean() / prod_err.mean()),
        float(np.percentile(boot, 2.5)),
        float(np.percentile(boot, 97.5)),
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
    gain, low, high = bootstrap_gain_pct(ref_all, chal_all)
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
