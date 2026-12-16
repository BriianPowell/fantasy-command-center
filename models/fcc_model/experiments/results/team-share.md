# Team and player share signals (`team_share_experiment`)

The Draft Room strategy score (`src/strategy/teamOpportunity.ts`) has hand-set weights for
a team's point share at a position, the player's own share, and a rising/falling trend.
No team data reaches the app today (the profiles default to an empty object), so these
terms currently add nothing. `uv run python -m fcc_model.experiments.team_share_experiment` asks
whether each signal improves a projection that already knows points per game (nflverse
2006-2025, 19 transitions; rule pre-registered in the module: 75% of folds, at least 1%
MAE gain, interval above zero).

**Result: one pass in 12, and no basis for the hand-set weights.**

| Signal                         | QB                 | RB                 | WR                 | TE                  |
| ------------------------------ | ------------------ | ------------------ | ------------------ | ------------------- |
| team share of position points  | +0.1%              | 0.0%               | 0.0%               | -0.1%               |
| player share of team position  | -0.3%              | +0.7% (0.1 to 1.3) | +0.1%              | +0.6% (-0.2 to 1.3) |
| change in player share (trend) | +2.1% (0.2 to 4.2) | +0.1%              | +1.0% (0.3 to 1.8) | +0.2%               |

The trend passes at QB only (14 of 18 transitions), and QB share mostly moves when a
starter loses games or the job, which the games-played model already captures. WR trend
is close but misses the fold bar (13 of 18). Team point share, the largest weight (18),
does nothing. Nothing is exported; the sensible change is to stop weighting team share and
let any trend term wait for the games-played model.

Module: [`team_share_experiment.py`](../team_share_experiment.py). Back to the [experiments index](../README.md).
