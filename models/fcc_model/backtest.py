"""Backtest: what the model would have said about each player vs how they ended up.

For a held-out season transition (say 2024->2025) the fit and the floor/ceiling band
are trained only on the other transitions, then applied to the players who qualified in
the first season. The result is one row per player with the prediction, the band and
the actual points per game, so a notebook can show hits and misses.

Only players who qualified in both seasons appear (the join the model is fit on), so
players who got hurt or lost their job and fell below the qualification bar are not
shown. That flatters the model a little; the band coverage gate has the same limit.
"""

from __future__ import annotations

import pandas as pd

from .bands import fit_band, held_out_folds, predict
from .projections import VALIDATED_POSITIONS
from .transitions import collect_score_transition_pairs

OUTCOMES = ("below floor", "within band", "above ceiling")


def backtest_transition(
    scores: pd.DataFrame, seasons: list[str], transition: str
) -> pd.DataFrame:
    """Per-player out-of-sample predictions for one `A->B` transition."""
    frames: list[pd.DataFrame] = []
    for position in VALIDATED_POSITIONS:
        pairs = collect_score_transition_pairs(scores, position, seasons)
        if pairs.empty:
            continue
        for name, train, test, residuals in held_out_folds(pairs):
            if name != transition:
                continue
            band = fit_band(residuals["pred"], residuals["resid"])
            predicted = predict(train, test)
            frame = test[["playerName", "fppg", "fppgNext"]].copy()
            frame.insert(0, "position", position)
            frame["pred"] = predicted.clip(min=0).round(1)
            frame["floor"] = band.floor(predicted).clip(min=0).round(1)
            frame["ceiling"] = band.ceiling(predicted).clip(min=0).round(1)
            frames.append(frame)

    if not frames:
        return pd.DataFrame()

    rows = pd.concat(frames, ignore_index=True).rename(
        columns={"fppg": "priorFppg", "fppgNext": "actual"}
    )
    rows["actual"] = rows["actual"].round(1)
    rows["error"] = (rows["actual"] - rows["pred"]).round(1)
    rows["outcome"] = OUTCOMES[1]
    rows.loc[rows["actual"] < rows["floor"], "outcome"] = OUTCOMES[0]
    rows.loc[rows["actual"] > rows["ceiling"], "outcome"] = OUTCOMES[2]
    return rows.sort_values("pred", ascending=False, ignore_index=True)


def summarize(rows: pd.DataFrame) -> pd.DataFrame:
    """Per-position count, MAE, bias, and share of players in each outcome."""
    if rows.empty:
        return pd.DataFrame()
    out = []
    for position, group in rows.groupby("position"):
        shares = group["outcome"].value_counts(normalize=True) * 100
        out.append(
            {
                "position": position,
                "n": len(group),
                "mae": round(float(group["error"].abs().mean()), 2),
                "bias": round(float(group["error"].mean()), 2),
                **{
                    label: round(float(shares.get(label, 0.0)), 1) for label in OUTCOMES
                },
            }
        )
    return pd.DataFrame(out)
