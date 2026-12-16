# Age experiment (gates #40)

`uv run python -m fcc_model.experiments.age_experiment` asks whether Sleeper birth dates improve
the shipped fit (next-season points per game on this season's). Age is measured on
September 1 of the season being predicted from; 98 to 100% of pairs had a birth
date. Experience is not tested: Sleeper only stores the current `years_exp`, so it
can't be rebuilt for past seasons without leaking the present. Same pre-registered
rule as the history experiment (beats the reference in at least folds minus one
held-out transitions, pooled MAE reduction of at least 1%, bootstrap 95% interval
excluding zero), 12 comparisons (3 age forms x 4 positions), each against the
shipped fit.

| Position | Age (linear) gain, 95% CI | Age curve gain, 95% CI | Past-30 cliff gain |
| -------- | ------------------------- | ---------------------- | ------------------ |
| QB       | 0.1% (-2.4 to 2.7)        | -0.2% (-3.1 to 2.8)    | 2.0% (-1.0 to 5.2) |
| RB       | 1.1% (-1.8 to 3.9)        | 1.2% (-1.7 to 4.1)     | -0.3%              |
| WR       | **3.4% (0.9 to 5.9)**     | **3.7% (1.2 to 6.3)**  | 0.4%               |
| TE       | 0.4% (-1.7 to 2.6)        | 0.2% (-1.9 to 2.3)     | 0.0%               |

Only WR passes (4 of 4 folds for both the linear and curve forms). That is 2 of 12
correlated comparisons at one position, so it is suggestive, not conclusive. The
direction is sensible and consistent: about -0.2 points per game per year of age at
WR (22 vs 30 is roughly 1.7 points per game), and RB has nearly the same slope
(-0.27) but too few pairs (339) to clear the interval. QB and TE show nothing, and a
late-career cliff beats the plain age trend nowhere. The practical gain is small:
about 0.06 points per game of average error at WR.

Module: [`age_experiment.py`](../age_experiment.py). Back to the [experiments index](../README.md).
