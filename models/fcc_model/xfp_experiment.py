"""Does a luck correction (expected points from usage) improve next-season projections?

A player whose touchdowns and yards ran ahead of what his carries and targets
usually produce tends to fall back, and the reverse. ffopportunity (nflverse, play by
play) gives every player-week an expected value for each stat given the opportunity.
Summing a season gives expected points per game; the gap to actual points is luck.

Points here use a fixed formula applied identically to actual and expected stats
(`points`): 0.04 per passing yard, 4 per passing TD, -1 per interception, 0.1 per
rushing or receiving yard, 6 per rushing or receiving TD, 2 per two-point conversion.
Fumbles are left out because no expected value exists for them. Projections still
predict the shipped target (next-season points per game); xFP only enters as a
feature, `xfp_ppg`.

Pre-registered decision rule (written before the first run). Reference everywhere is
the shipped form: next-season points per game on this season's points per game, per
position, leave-one-transition-out. Challengers:

- `fppg + xfp`: adds expected points per game.
- `xfp only`: expected points per game replaces actual.

A challenger "helps" at a position only if it beats the reference in at least
`FOLD_SHARE` of the held-out transitions (at least 3 of 4 on the five FantasyPros
seasons), cuts pooled MAE by at least `MIN_GAIN_PCT`, and its bootstrap 95% interval
excludes zero.

Two tables, 8 comparisons each:

- primary: the FantasyPros table the model ships on (2021-2025, 4 transitions);
- confirmation: nflverse 2006-2025 (19 transitions), joined by player id.

A feature ships at a position only if it helps in BOTH tables. A pass in one table is
suggestive only. (The confirmation table covers an older, different pool, and an
earlier experiment found older seasons hurt; it is a check on the direction, not the
magnitude.)

Run: `uv run python -m fcc_model.xfp_experiment`.
"""

from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd

from .history_experiment import (
    POSITIONS,
    Predictor,
    build_pairs,
    compare,
    ols,
    season_table,
)
from .io import load_json_artifact, load_production_scores
from .long_history import CACHE_DIR, available_seasons, build_long_table
from .source_experiment import player_key

FOLD_SHARE = 0.75
MIN_GAIN_PCT = 1.0
STAT_COLUMNS = (
    "pass_yards_gained",
    "pass_touchdown",
    "pass_interception",
    "pass_two_point_conv",
    "rush_yards_gained",
    "rush_touchdown",
    "rush_two_point_conv",
    "rec_yards_gained",
    "rec_touchdown",
    "rec_two_point_conv",
)
POINT_WEIGHTS = {
    "pass_yards_gained": 0.04,
    "pass_touchdown": 4.0,
    "pass_interception": -1.0,
    "pass_two_point_conv": 2.0,
    "rush_yards_gained": 0.1,
    "rush_touchdown": 6.0,
    "rush_two_point_conv": 2.0,
    "rec_yards_gained": 0.1,
    "rec_touchdown": 6.0,
    "rec_two_point_conv": 2.0,
}

REFERENCE = ols(["fppg"])
CHALLENGERS: tuple[tuple[str, Predictor], ...] = (
    ("fppg+xfp", ols(["fppg", "xfp_ppg"])),
    ("xfp_only", ols(["xfp_ppg"])),
)


def points(frame: pd.DataFrame, suffix: str = "") -> pd.Series:
    """Season points from stat columns; `suffix="_exp"` uses the expected stats."""
    total = pd.Series(0.0, index=frame.index)
    for column, weight in POINT_WEIGHTS.items():
        total = total + frame[f"{column}{suffix}"].fillna(0) * weight
    return total


def season_expected_points(weekly: pd.DataFrame) -> pd.DataFrame:
    """One row per player-season: actual and expected points over the same stats."""
    frame = weekly[weekly["position"].isin(POSITIONS)].copy()
    frame["actual_pts"] = points(frame)
    frame["expected_pts"] = points(frame, "_exp")
    grouped = frame.groupby(["player_id", "season"], as_index=False).agg(
        name=("full_name", "last"),
        position=("position", "last"),
        actual_pts=("actual_pts", "sum"),
        expected_pts=("expected_pts", "sum"),
    )
    grouped["season"] = grouped["season"].astype(str)
    return grouped


def load_season_expected(season: int, *, refresh: bool = False) -> pd.DataFrame:
    import nflreadpy

    path = CACHE_DIR / f"ffopportunity_season_{season}.csv"
    if refresh or not path.is_file():
        weekly = nflreadpy.load_ff_opportunity([season], stat_type="weekly")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            season_expected_points(weekly.to_pandas()).to_csv(index=False),
            encoding="utf-8",
        )
    return pd.read_csv(
        io.StringIO(path.read_text(encoding="utf-8")), dtype={"season": str}
    )


def attach_xfp(
    table: pd.DataFrame, expected: pd.DataFrame, *, by_id: bool
) -> pd.DataFrame:
    """Add `xfp_ppg` (expected points per game); rows without a match are dropped."""
    out = table.copy()
    if by_id:
        right = expected.rename(columns={"player_id": "playerId"})[
            ["playerId", "season", "expected_pts"]
        ]
        out = out.merge(right, on=["playerId", "season"], validate="many_to_one")
    else:
        out["key"] = out["playerName"].map(player_key) + "|" + out["position"]
        right = expected.assign(
            key=expected["name"].map(player_key) + "|" + expected["position"]
        )
        right = right.drop_duplicates(["key", "season"], keep=False)[
            ["key", "season", "expected_pts"]
        ]
        out = out.merge(right, on=["key", "season"], validate="many_to_one")
    out["xfp_ppg"] = out["expected_pts"] / out["games"].astype(float)
    return out


def run(table: pd.DataFrame, seasons: list[str]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position in POSITIONS:
        pairs = build_pairs(
            table, seasons, position, with_prev=False, extra=("xfp_ppg",)
        )
        for label, challenger in CHALLENGERS:
            result = compare(pairs, REFERENCE, challenger)
            rows.append({"challenger": label, "position": position, **result})
    out = pd.DataFrame(rows)
    out["helps"] = [passes_rule(row) for row in out.to_dict("records")]
    return out


def passes_rule(row: dict[str, Any]) -> bool:
    folds = row.get("folds", 0)
    if not folds or "gain_pct" not in row:
        return False
    return bool(
        row["fold_wins"] >= int(np.ceil(FOLD_SHARE * folds))
        and row["gain_pct"] >= MIN_GAIN_PCT
        and row["ci_low"] > 0
    )


def ship_decision(primary: pd.DataFrame, confirmation: pd.DataFrame) -> pd.DataFrame:
    """Per challenger and position: ships only if it helps in both tables."""
    merged = primary.merge(
        confirmation,
        on=["challenger", "position"],
        suffixes=("_primary", "_confirmation"),
    )
    merged["ships"] = merged["helps_primary"] & merged["helps_confirmation"]
    return merged[
        [
            "challenger",
            "position",
            "gain_pct_primary",
            "ci_low_primary",
            "helps_primary",
            "gain_pct_confirmation",
            "ci_low_confirmation",
            "helps_confirmation",
            "ships",
        ]
    ]


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    fp_table = season_table(scores, records)
    nfl_seasons = available_seasons()
    nfl_table = build_long_table(nfl_seasons)
    expected = pd.concat(
        [load_season_expected(season) for season in nfl_seasons], ignore_index=True
    )
    fp_window = [str(season) for season in meta["seasons"]]
    primary = run(attach_xfp(fp_table, expected, by_id=False), fp_window)
    confirmation = run(
        attach_xfp(nfl_table, expected, by_id=True), [str(s) for s in nfl_seasons]
    )
    with pd.option_context("display.width", 240, "display.max_columns", None):
        print("Primary: FantasyPros 2021-2025")
        print(primary.to_string(index=False))
        print("\nConfirmation: nflverse 2006-2025")
        print(confirmation.to_string(index=False))
        print("\nShip decision")
        print(ship_decision(primary, confirmation).to_string(index=False))


if __name__ == "__main__":
    main()
