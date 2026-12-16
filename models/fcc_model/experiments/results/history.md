# How good is the shipped projection, and can history improve it?

`uv run python -m fcc_model.experiments.history_experiment` runs the same style of test
(next-season points per game from season N, leave-one-transition-out validation,
bootstrap interval on the pooled error, fixed pass rule) against stronger
baselines than "predict the average".

**Persistence is a strong baseline.** Predicting "next year equals this year"
beats the average by 35 to 43% at RB, WR and TE (intervals well above zero), but
not at QB (3%, interval -17% to +22%).

**The shipped fit does not beat persistence.** It lost to it at RB (-4%), WR (-1%)
and TE (-10%, interval -17.5% to -2.3%), and only won at QB (+10%, interval
including zero). Cause, found after the first run: `productionScore` is a
rank-scaled score that correlates only 0.92 to 0.95 with points per game, so
fitting on it throws information away. Fitting the same regression on raw points
per game beats the shipped fit at RB (+6.7%, 2.3 to 11.0), WR (+7.6%, 4.2 to 10.7)
and TE (+12.5%, 7.2 to 17.8), winning all four folds at each; QB is +1.4% (not
distinguishable from zero). Against persistence, raw points per game is
significantly better at WR (+6.6%) and positive but within noise at RB, TE and QB.
The regression slopes show how much to shrink: about 0.77 to 0.79 at RB/WR/TE and
0.52 at QB.

**Nothing else clears the bar once raw points are used.** A touchdown-rate split
added nothing (and overfit at QB). Opportunity (carries plus targets for RB,
targets for WR/TE) looked strong against the shipped fit (+6.5% to +7.3%) but adds
only +1.3%, +1.8% and -0.1% on top of raw points per game, all within noise, so it
was compensating for the lossy score. A second season of history is positive in
every raw-points comparison (+1% to +7%) but significant nowhere; in the
pre-registered test only WR passed (+3.7%, interval 0.4 to 6.7), and it needs
three consecutive qualified seasons, so n falls to 71 to 293.

Limits: four held-out transitions, 125 to 523 pairs per position, 32
pre-registered comparisons (so a lone pass is suggestive), and the post-hoc
diagnostics were added after seeing results.

**What changed as a result.** The projection now fits on raw points per game
(the artifact records `"predictor": "fantasyPointsPerGame"`), not `productionScore`.
Cross-validated improvement over the average rose at every position (QB 11.9 to
13.2%, RB 41.1 to 45.1%, WR 34.1 to 39.2%, TE 31.1 to 39.8%). Order within a
position is almost unchanged (rank correlation 0.999 or better, same top 12 and
top 24), but projected levels moved: QB up about 6 points per season, WR down
about 9, RB down about 5, TE down about 2, with slightly tighter floor/ceiling
bands. The old fit also under-scaled TEs badly, so TE overall ranks improved
(for example one elite TE moved from 212th to 79th).

## Second season of history, revisited

The original run tested a second season against the rank-scaled score. Revisited on
the shipped points-per-game fit (`fppg` vs `fppg` + prior-season `fppg`, players with
three consecutive qualified seasons, 3 held-out transitions): every position's
estimate favors a second season (QB +6.7%, RB +1.2%, WR +2.8%, TE +3.5%) but no single
interval excludes zero, because these samples are small (71 to 293 pairs). Pooled
across positions (post-hoc, each position's errors scaled by its own reference MAE),
the fitted model gains 2.9% (95% interval 1.1 to 4.9, 724 pairs). The prior season
gets a consistent weight of about 0.17 to 0.34 beside the current one (0.25 at WR
and TE). Plain averaging the two seasons is worse (-4.5% pooled).

Not shipped: the gain is real but small, and only about half of the 2025 cohort has
two prior qualified seasons (for example 62 of 122 RBs), so a two-season model would
need a one-season fallback for the rest and would improve average error by roughly
1.5% across the board. Revisit when 2026 adds a fourth transition and a larger
three-season sample.

Module: [`history_experiment.py`](../history_experiment.py). Back to the [experiments index](../README.md).
