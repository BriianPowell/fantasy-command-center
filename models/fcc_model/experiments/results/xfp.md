# Expected-points luck correction (`xfp_experiment`)

`uv run python -m fcc_model.experiments.xfp_experiment` tests whether season expected points per
game (ffopportunity, from usage) improve the shipped projection. Points use one fixed
formula on actual and expected stats (fumbles excluded). The rule was written before the
first run: a feature must win at least 75% of folds, cut MAE by at least 1%, and have a
95% interval above zero, in BOTH the FantasyPros table (2021-2025, 4 folds) and nflverse
2006-2025 (19 folds).

**Result: nothing ships.** Adding xFP to the shipped fit (`fppg + xfp`):

| Position | FantasyPros 2021-25 | nflverse 2006-25    |
| -------- | ------------------- | ------------------- |
| QB       | +2.6% (-2.7 to 7.9) | +0.2% (-1.1 to 1.5) |
| RB       | -0.1% (-1.7 to 1.4) | +0.4% (-0.2 to 0.9) |
| WR       | +2.3% (-0.5 to 5.1) | +0.9% (0.1 to 1.6)  |
| TE       | +0.7% (-1.5 to 3.0) | +1.2% (0.0 to 2.3)  |

Replacing actual points with xFP alone is worse everywhere on the long table (3-5%).
The direction is right at WR and TE and the long-table intervals just clear zero, but the
gains are under the 1% bar there, so this is weak evidence of a small effect, not a
finding. Nothing was shipped. `xfp_ppg` stays useful as a descriptive Film Room number
(points over expected), which is how waiver signals already use it.

Module: [`xfp_experiment.py`](../xfp_experiment.py). Back to the [experiments index](../README.md).
