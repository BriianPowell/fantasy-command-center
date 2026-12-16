"""Do WOPR, red-zone share and efficiency metrics improve the shipped projection? (#39)

The shipped fit regresses next-season points per game on this season's points per
game. Each spec adds opportunity or efficiency metrics (`opportunity.py`) to that fit
and is compared with it on identical held-out pairs (leave-one-transition-out,
pooled-error bootstrap), using the same pre-registered rule as the history and age
experiments: it must beat the reference in at least (folds - 1) transitions, cut
pooled MAE by at least `MIN_GAIN_PCT`, and have a bootstrap 95% interval excluding
zero.

Pre-registered specs (fixed before looking at results), 16 comparisons:

- WR and TE: `wopr`, `air_share`, `rz_share`, `brk_rate`, and `wopr + rz_share +
  brk_rate` together (5 each).
- RB: `rz_share`, `brk_rate`, and both (3). The RB report has no air yards.
- QB: `air_per_att`, `deep_rate`, `rz_att_pg` (3).

16 tests at a 95% interval will produce a false pass or two by chance, so a lone
pass is suggestive, not conclusive.

Run: `uv run python -m fcc_model.experiments.opportunity_experiment`.
"""

from __future__ import annotations

import pandas as pd

from ..io import load_json_artifact, load_production_scores
from ..opportunity import KEYS, opportunity_table
from .harness import build_pairs, compare, ols, season_table

SPECS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    *(
        (position, label, features)
        for position in ("WR", "TE")
        for label, features in (
            ("wopr", ("wopr",)),
            ("air_share", ("air_share",)),
            ("rz_share", ("rz_share",)),
            ("brk_rate", ("brk_rate",)),
            ("wopr+rz+brk", ("wopr", "rz_share", "brk_rate")),
        )
    ),
    ("RB", "rz_share", ("rz_share",)),
    ("RB", "brk_rate", ("brk_rate",)),
    ("RB", "rz+brk", ("rz_share", "brk_rate")),
    ("QB", "air_per_att", ("air_per_att",)),
    ("QB", "deep_rate", ("deep_rate",)),
    ("QB", "rz_att_pg", ("rz_att_pg",)),
)


def with_opportunity(table: pd.DataFrame, opportunity: pd.DataFrame) -> pd.DataFrame:
    """Join the metrics onto the season table (one row per player-season)."""
    return table.merge(opportunity, on=KEYS, how="left", validate="many_to_one")


def run_opportunity_experiment(
    table: pd.DataFrame,
    seasons: list[str],
    specs: tuple[tuple[str, str, tuple[str, ...]], ...] = SPECS,
) -> pd.DataFrame:
    reference = ols(["fppg"])
    rows = []
    for position, label, features in specs:
        pairs = build_pairs(table, seasons, position, with_prev=False, extra=features)
        rows.append(
            {
                "position": position,
                "spec": label,
                **compare(pairs, reference, ols(["fppg", *features])),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    advanced = load_json_artifact("advanced_player_rows.json")["records"]
    table = with_opportunity(season_table(scores, records), opportunity_table(advanced))
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print(run_opportunity_experiment(table, meta["seasons"]).to_string(index=False))


if __name__ == "__main__":
    main()
