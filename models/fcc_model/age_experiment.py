"""Does a player's age improve the shipped next-season projection? (gates issue #40)

The shipped projection regresses next-season points per game on this season's points
per game (`projections.py`). Issue #40 proposes joining Sleeper age/experience curves.
This module asks first whether age carries any held-out signal, on the same footing
as the other experiments (leave-one-transition-out CV, pooled-error bootstrap).

Age is measured on September 1 of the season being predicted from, using the Sleeper
`birth_date`. Experience is not tested: Sleeper only stores the current `years_exp`,
so it cannot be reconstructed for past seasons without leaking the present.

Pre-registered comparisons (fixed before looking at results), each against the
shipped fit `fppg` at the same position, so 12 in total (3 questions x 4 positions):

- `age_linear`: adds age.
- `age_curve`: adds age and age squared (both centred), a general curve.
- `age_cliff`: adds years past 30, a late-career decline that is flat before it.

A challenger "helps" only if ALL of: it beats the reference in at least (folds - 1)
held-out transitions, the pooled MAE reduction is at least `MIN_GAIN_PCT` percent, and
the bootstrap 95% interval of that reduction excludes zero. One pass at one position
out of 12 is suggestive, not conclusive.

Run: `uv run python -m fcc_model.age_experiment`.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from .history_experiment import (
    POSITIONS,
    build_pairs,
    compare,
    ols,
    season_table,
)
from .io import load_json_artifact, load_production_scores
from .sleeper import (
    index_sleeper_players,
    match_sleeper_player,
    resolve_sleeper_players,
)

CENTRE_AGE = 26.0
CLIFF_AGE = 30.0
DAYS_PER_YEAR = 365.25

COMPARISONS: tuple[tuple[str, list[str]], ...] = (
    ("age_linear", ["fppg", "age"]),
    ("age_curve", ["fppg", "age", "age_sq"]),
    ("age_cliff", ["fppg", "past_cliff"]),
)


def birth_dates(
    table: pd.DataFrame,
    players_by_id: dict[str, Any],
    sleeper_index: dict[str, list[dict[str, Any]]],
) -> dict[tuple[str, str], date]:
    """(playerName, position) -> birth date, for unambiguous Sleeper matches."""
    found: dict[tuple[str, str], date] = {}
    for row in table.drop_duplicates(["playerName", "position", "team"]).to_dict(
        "records"
    ):
        key = (row["playerName"], row["position"])
        if key in found:
            continue
        match = match_sleeper_player(
            row["playerName"], row["position"], row.get("team"), sleeper_index
        )
        if match["status"] != "matched":
            continue
        raw = (players_by_id.get(match["player_id"]) or {}).get("birth_date")
        if raw:
            found[key] = date.fromisoformat(raw)
    return found


def add_age(pairs: pd.DataFrame, position: str, born: dict) -> pd.DataFrame:
    """Age columns for each pair (rows without a known birth date are dropped)."""
    if pairs.empty:
        return pairs
    out = pairs.copy()
    ages = []
    for row in out.to_dict("records"):
        birth = born.get((row["playerName"], position))
        season = int(str(row["transition"]).split("->")[0])
        ages.append(
            np.nan
            if birth is None
            else (date(season, 9, 1) - birth).days / DAYS_PER_YEAR
        )
    out["age"] = ages
    out = out.dropna(subset=["age"]).copy()
    centred = out["age"] - CENTRE_AGE
    out["age_sq"] = centred**2
    out["age"] = centred
    out["past_cliff"] = (out["age"] + CENTRE_AGE - CLIFF_AGE).clip(lower=0)
    return out


def run_age_experiment(
    table: pd.DataFrame,
    seasons: list[str],
    born: dict,
    positions: tuple[str, ...] = POSITIONS,
) -> pd.DataFrame:
    shipped = ols(["fppg"])
    rows = []
    for position in positions:
        raw = build_pairs(table, seasons, position, with_prev=False)
        pairs = add_age(raw, position, born)
        coverage = round(100 * len(pairs) / len(raw), 1) if len(raw) else 0.0
        for label, columns in COMPARISONS:
            rows.append(
                {
                    "question": label,
                    "position": position,
                    "age_coverage_pct": coverage,
                    **compare(pairs, shipped, ols(columns)),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    table = season_table(scores, records)
    sleeper = resolve_sleeper_players()
    index = index_sleeper_players(sleeper["players"], include_inactive=True)
    born = birth_dates(table, sleeper["players"], index)
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print(run_age_experiment(table, meta["seasons"], born).to_string(index=False))


if __name__ == "__main__":
    main()
