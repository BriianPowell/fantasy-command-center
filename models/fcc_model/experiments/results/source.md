# Source decision: nflverse vs FantasyPros (`source_experiment`)

`uv run python -m fcc_model.experiments.source_experiment` tests whether nflverse can replace
FantasyPros as the model's source. The rule was written in the module docstring before
the first run. The test set is the four held-out 2021-2025 transitions, restricted to
players present in both sources, with each arm scored against both sources' "actual".

**Verdict under the pre-registered rule: keep FantasyPros.**

- **Numbers agree.** Per season, matched-player points per game correlate 0.998-0.999
  and differ by 0.07-0.19 on average (passes).
- **Coverage fails.** nflverse has a row for 95-97% of FantasyPros' qualified skill
  player-seasons; the bar was 98%. The misses are mostly fullbacks (nflverse labels
  them FB) and name or position-label differences (Hollywood Brown, Connor Heyward).
- **Not non-inferior at RB, WR, TE.** With the same model, the nflverse five-season
  fit is 1.7% (RB), 0.9% (WR) worse than the FantasyPros fit on nflverse actuals, and
  2.0% (RB), 1.4% (WR), 2.9% (TE) worse on FantasyPros actuals, with intervals
  excluding zero for RB under both truths. QB and TE (nflverse truth) are level. The
  FantasyPros table has about 10% more RB/WR/TE training pairs, with lower average
  points per game, so the difference looks like the player pool, not point values.
- **Long history hurts.** Fitting on 2006-2025 instead of 2021-2025 raises pooled MAE by
  2.3% (interval 1.4 to 3.3 worse); an honest past-only fit is slightly worse still.
  Post-hoc, MAE rises steadily with the window at RB, WR and TE (RB 2.50 within 3
  seasons, 2.58 with all), so recent seasons carry the signal.

What would change the verdict: a fullback/position-label crosswalk and a qualification
rule that matches FantasyPros' pool, then re-running; and any use of the long history
needs recency weighting, not a longer window. Nothing was shipped.

Module: [`source_experiment.py`](../source_experiment.py). Back to the [experiments index](../README.md).
