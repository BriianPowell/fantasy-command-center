"""Do Vegas implied team totals improve the shipped projection? (#41)

Two signals from `nflverse.py`, tested separately and together against the shipped fit
(next-season points per game on this season's), on identical held-out pairs with the
same pre-registered rule as the other experiments (beat the reference in at least
folds - 1 transitions, cut pooled MAE by at least `MIN_GAIN_PCT`, bootstrap 95%
interval excluding zero):

- `lagged`: the player's team's average implied total in the season being predicted
  from. Always available at draft time, but it is just another lagged team-quality
  signal.
- `week1`: the player's next-season team's week-1 implied total. A preseason proxy
  that is only available in the days before kickoff (lines are not posted earlier),
  and a single game, so it also carries opponent and venue noise.
- `both`.

12 comparisons (3 signals x 4 positions, fixed before looking at results). The issue
expects the strongest effect at QB, moderate at WR/TE and weak at RB.

Run: `uv run python -m fcc_model.experiments.vegas_experiment`.
"""

from __future__ import annotations

import pandas as pd

from ..io import load_json_artifact, load_production_scores
from .harness import build_pairs, compare, ols, season_table

POSITIONS = ("QB", "RB", "WR", "TE")
SIGNALS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("lagged", ("implied_avg",), ()),
    ("week1", (), ("implied_wk1",)),
    ("both", ("implied_avg",), ("implied_wk1",)),
)


def with_implied_totals(table: pd.DataFrame, totals: list[dict]) -> pd.DataFrame:
    """Attach each row's team-season implied totals (many rows per team-season)."""
    implied = pd.DataFrame(totals).rename(
        columns={
            "avgImpliedTotal": "implied_avg",
            "week1ImpliedTotal": "implied_wk1",
        }
    )[["team", "season", "implied_avg", "implied_wk1"]]
    return table.merge(
        implied, on=["team", "season"], how="left", validate="many_to_one"
    )


def run_vegas_experiment(
    table: pd.DataFrame,
    seasons: list[str],
    positions: tuple[str, ...] = POSITIONS,
) -> pd.DataFrame:
    reference = ols(["fppg"])
    rows = []
    for position in positions:
        for label, extra, next_extra in SIGNALS:
            pairs = build_pairs(
                table,
                seasons,
                position,
                with_prev=False,
                extra=extra,
                next_extra=next_extra,
            )
            columns = [*extra, *(f"next_{column}" for column in next_extra)]
            rows.append(
                {
                    "position": position,
                    "signal": label,
                    **compare(pairs, reference, ols(["fppg", *columns])),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    totals = load_json_artifact("team_implied_totals.json")["records"]
    table = with_implied_totals(season_table(scores, records), totals)
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print(run_vegas_experiment(table, meta["seasons"]).to_string(index=False))


if __name__ == "__main__":
    main()
