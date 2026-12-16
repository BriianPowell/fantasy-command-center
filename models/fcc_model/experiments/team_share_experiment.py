"""Do team point share and a player's share of it predict next season beyond his rate?

The Draft Room's strategy score (`src/strategy/teamOpportunity.ts`) adds hand-set
weights for a team's share of fantasy points at a position, the player's own share of
that position's points, and whether his share is rising or falling. None of that has
been tested, and no team data reaches the app yet. Before exporting any, this asks
whether those three signals improve a projection that already knows the player's
points per game.

Features (nflverse 2006-2025, skill positions, points in the shipped standard scoring;
points are `fppg * games`, shares are over players in the table):

- `team_pos_share`: the team's points at this position over its QB+RB+WR+TE points.
- `player_share`: the player's points over his team's points at his position.
- `share_change`: `player_share` minus the same player's share the season before
  (needs a prior season, so those players only).

Pre-registered decision rule (written before the first run). Reference is the shipped
form, next-season points per game on this season's, per position,
leave-one-transition-out over 19 transitions. A feature (added to the reference fit)
"helps" at a position only if it beats the reference in at least `FOLD_SHARE` (75%) of
transitions, cuts pooled MAE by at least `MIN_GAIN_PCT` (1%), and its bootstrap 95%
interval excludes zero. 12 comparisons, so one lone pass is suggestive, not conclusive.
Only features that help are candidates to export; the rest should not get a weight in
the strategy score.

Run: `uv run python -m fcc_model.experiments.team_share_experiment`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..long_history import available_seasons, build_long_table
from .harness import POSITIONS, build_pairs, compare, ols

FOLD_SHARE = 0.75
MIN_GAIN_PCT = 1.0
FEATURES = ("team_pos_share", "player_share", "share_change")
REFERENCE = ols(["fppg"])


def add_shares(table: pd.DataFrame) -> pd.DataFrame:
    """Team position share, player share and the change in player share."""
    out = table.copy()
    out["points"] = out["fppg"] * out["games"]
    team_pos = out.groupby(["team", "season", "position"])["points"].transform("sum")
    team = out.groupby(["team", "season"])["points"].transform("sum")
    out["team_pos_share"] = team_pos / team.where(team > 0)
    out["player_share"] = out["points"] / team_pos.where(team_pos > 0)
    out = out.sort_values(["playerId", "position", "season"])
    previous = out.groupby(["playerId", "position"])["player_share"].shift()
    consecutive = (
        out.groupby(["playerId", "position"])["season"].shift().astype(float)
        == out["season"].astype(float) - 1
    )
    out["share_change"] = (out["player_share"] - previous).where(consecutive)
    return out.reset_index(drop=True)


def passes_rule(row: dict[str, Any]) -> bool:
    folds = row.get("folds", 0)
    if not folds or "gain_pct" not in row:
        return False
    return bool(
        row["fold_wins"] >= int(np.ceil(FOLD_SHARE * folds))
        and row["gain_pct"] >= MIN_GAIN_PCT
        and row["ci_low"] > 0
    )


def run(table: pd.DataFrame, seasons: list[str]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs = build_pairs(
            table, seasons, position, with_prev=False, extra=FEATURES[:2]
        )
        with_change = build_pairs(
            table, seasons, position, with_prev=False, extra=FEATURES
        )
        for feature in FEATURES:
            data = with_change if feature == "share_change" else pairs
            result = compare(data, REFERENCE, ols(["fppg", feature]))
            rows.append({"feature": feature, "position": position, **result})
    out = pd.DataFrame(rows)
    out["helps"] = [passes_rule(row) for row in out.to_dict("records")]
    return out


def main() -> None:
    seasons = available_seasons()
    table = add_shares(build_long_table(seasons))
    labels = [str(season) for season in seasons]
    with pd.option_context("display.width", 240, "display.max_columns", None):
        print(run(table, labels).to_string(index=False))


if __name__ == "__main__":
    main()
