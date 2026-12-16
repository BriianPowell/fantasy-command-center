# Does line and QB context improve projections?

No. `uv run python -m fcc_model.experiments.context_experiment` compares, on identical rows,
the shipped production-only projection with one that adds the context named in
issue #33 (QB: pass protection; RB: run blocking; WR/TE: lead-QB score plus pass
protection; DEF: pass rush). Both predict next-season points per game from
season N data, scored with the same leave-one-transition-out validation as the
shipped projections. The decision rule was fixed before the first run: context
must win at least 3 of 4 held-out transitions, cut pooled error by at least 1%,
and have a bootstrap 95% interval that excludes zero.

Result on 2021-2025 (n = 125 to 523 pairs per position): context never helped.
Every point estimate for the pooled error change was between +0.2% and -1.6%,
no variant won the required three folds with an interval above zero, and no
context coefficient had an absolute t-statistic above 1.1. The best case
(WR, new team) gained 0.2% with an interval of -0.4% to +0.8%, so even the
optimistic end is about 1%. The harness itself is tested: it detects a planted
effect and rejects pure noise (`tests/experiments/test_context_experiment.py`).

Two further notes. DEF production does not beat a predict-the-average baseline
at all (error 1.408 against 1.400), which is why DEF is not in the projections.
And the D-line pass-rush proxy is built from the same sacks and takeaways that
DEF production uses, so it could not add independent information anyway.

Limits: the line proxies come from FantasyPros pressure and carry data, not
grade-based sources, and only additive linear effects on the next season's
points per game were tested.

Module: [`context_experiment.py`](../context_experiment.py). Back to the [experiments index](../README.md).
