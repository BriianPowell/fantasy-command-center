# Twenty seasons of history (`long_history`)

`uv run python -m fcc_model.experiments.long_history_experiment` re-runs the age and second-season
questions on nflverse 2006-2025 (19 transitions, 11,181 player-seasons), with the same
reference as before (next-season points per game regressed on this season's, per
position). Under the pre-registered rule (beat the reference in at least folds - 1
transitions, gain at least 1%, bootstrap 95% CI excludes zero) **nothing passes**, but
the rule was set for about 4 transitions and is very strict at 18-19. Effects whose
interval excludes zero:

| Challenger                           | QB                 | RB                  | WR                 | TE                 |
| ------------------------------------ | ------------------ | ------------------- | ------------------ | ------------------ |
| second season (fppg + previous fppg) | +2.8% (0.3 to 5.3) | +1.5% (0.2 to 2.8)  | +3.3% (1.8 to 4.9) | +2.3% (0.5 to 4.2) |
| age, linear                          | -0.2%              | +1.1% (-0.0 to 2.3) | +2.4% (1.4 to 3.3) | +0.5%              |
| age, quadratic                       | -0.4%              | +1.2% (-0.0 to 2.4) | +2.6% (1.7 to 3.6) | +1.0% (0.1 to 1.9) |

Fold wins are the weak spot (WR second season wins 14 of 18 transitions, WR age 16 of
19). Reading these as "WR and probably a second season help, age at QB does not" is
reasonable, but any rule that scales the fold-win requirement to the number of folds
would be chosen after seeing these results, so it is post-hoc. Nothing has been shipped.

Module: [`long_history_experiment.py`](../long_history_experiment.py). Back to the [experiments index](../README.md).
