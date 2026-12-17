"""Is the shipped games model too harsh on players who had a short season?

Context. `games_model.py` projects next-season games as a straight line through last
season's availability. Wired into the board it sent several quarterbacks who played
7-9 games (Burrow, Daniels, Purdy) to about 7-8 projected games and from top-60 to
rank 400+. The experiment in `games_experiment.py` scored average accuracy over all
players, so it could not say whether the line is calibrated at the low end.

Data and sample are the same as `games_experiment.py` (nflverse 2006-2025, qualified
players with at least 6 games who appear the next season, 19 transitions).

Short season. Availability at or below `SHORT_SEASON` (0.65, about 11 of 17 games).

Reference. The shipped line (`last`). Challengers: `hinge` (adds a knot at 0.75
availability so the low end can bend away from the straight line), `buckets` (mean
next-season games within availability bands from training data, no line), `history`
(last plus three-season mean availability), `history+hinge`.

Pre-registered decision rule (written before the first run). A challenger replaces the
shipped line at a position only if both hold, using leave-one-transition-out error on
next-season total points (rate x games, as in `games_experiment.py`):
  1. Short-season rows: it beats the reference in at least `FOLD_SHARE` (75%) of the
     transitions that have short-season rows, cuts pooled MAE by at least
     `MIN_GAIN_PCT` (1%), and its bootstrap 95% interval excludes zero.
  2. All rows: it is not worse, pooled gain interval low end above `NON_INFERIOR` (-1%).
Bias (mean actual minus predicted games) of the reference on short seasons is reported
first; if it is within half a game, nothing is changed regardless of the rule.

Run: `uv run python -m fcc_model.experiments.games_calibration_experiment`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..games_model import build_pairs
from ..long_history import available_seasons, build_long_table
from .games_experiment import FOLD_SHARE, GamesModel, _linear, compare
from .harness import POSITIONS

SHORT_SEASON = 0.65
KNOT = 0.75
MIN_GAIN_PCT = 1.0
NON_INFERIOR = -1.0
BANDS = (0.0, 0.5, 0.65, 0.8, 0.9, 1.01)


def _short(frame: pd.DataFrame) -> pd.Series:
    return frame["avail"] <= SHORT_SEASON


def _with_hinge(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["hinge"] = (out["avail"] - KNOT).clip(lower=0)
    return out


def _buckets(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    train_band = pd.cut(train["avail"], BANDS, right=False)
    means = train.groupby(train_band, observed=True)["gamesNext"].mean()
    fallback = float(train["gamesNext"].mean())
    test_band = pd.cut(test["avail"], BANDS, right=False)
    return test_band.map(means).astype(float).fillna(fallback).to_numpy()


CHALLENGERS: tuple[tuple[str, GamesModel], ...] = (
    ("hinge", _linear(["avail", "hinge"])),
    ("buckets", _buckets),
    ("history", _linear(["avail", "avail_hist"])),
    ("history+hinge", _linear(["avail", "avail_hist", "hinge"])),
)
REFERENCE = _linear(["avail"])


def passes_rule(short: dict[str, Any], everyone: dict[str, Any]) -> bool:
    folds = short.get("folds", 0)
    return bool(
        folds
        and short["fold_wins"] >= int(np.ceil(FOLD_SHARE * folds))
        and short["gain_pct"] >= MIN_GAIN_PCT
        and short["ci_low"] > 0
        and everyone.get("ci_low", -np.inf) > NON_INFERIOR
    )


def bias_table(table: pd.DataFrame) -> pd.DataFrame:
    """Shipped line, in-sample: actual minus predicted games by availability band."""
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs, _ = build_pairs(table, position)
        x = np.column_stack([np.ones(len(pairs)), pairs["avail"]])
        beta = np.linalg.lstsq(x, pairs["gamesNext"].to_numpy(float), rcond=None)[0]
        pairs = pairs.assign(pred=np.clip(x @ beta, 0, 17))
        pairs["band"] = pd.cut(pairs["avail"], BANDS, right=False)
        for band, group in pairs.groupby("band", observed=True):
            rows.append(
                {
                    "position": position,
                    "band": str(band),
                    "n": len(group),
                    "actual_games": round(float(group["gamesNext"].mean()), 2),
                    "predicted_games": round(float(group["pred"].mean()), 2),
                    "bias": round(
                        float((group["gamesNext"] - group["pred"]).mean()), 2
                    ),
                }
            )
    return pd.DataFrame(rows)


def run(table: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs, _ = build_pairs(table, position)
        pairs = _with_hinge(pairs)
        for label, challenger in CHALLENGERS:
            short = compare(pairs, challenger, REFERENCE, subset=_short)
            everyone = compare(pairs, challenger, REFERENCE)
            rows.append(
                {
                    "challenger": label,
                    "position": position,
                    "short_n": short.get("n"),
                    "short_folds": short["folds"],
                    "short_gain": short.get("gain_pct"),
                    "short_ci_low": short.get("ci_low"),
                    "short_wins": short.get("fold_wins"),
                    "short_games_mae_ref": short.get("games_mae_reference"),
                    "short_games_mae_model": short.get("games_mae_model"),
                    "all_gain": everyone.get("gain_pct"),
                    "all_ci_low": everyone.get("ci_low"),
                    "helps": passes_rule(short, everyone),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    table = build_long_table(available_seasons())
    with pd.option_context("display.width", 240, "display.max_columns", None):
        print("Bias of the shipped line by availability band")
        print(bias_table(table).to_string(index=False))
        print("\nChallengers vs shipped line")
        print(run(table).to_string(index=False))


if __name__ == "__main__":
    main()
