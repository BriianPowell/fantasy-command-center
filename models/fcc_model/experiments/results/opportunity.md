# Opportunity metrics (#39)

The advanced reports carry columns that were never parsed. They are now mapped in
`ingest/schema_reports.json` (headers and row-count bounds unchanged, so existing
validation is untouched): receiving air yards, yards after catch, broken tackles,
catchable targets, drops and red-zone targets (WR/TE); broken tackles, receptions,
targets and red-zone targets (RB); air yards, deep passes of 20+, poor throws and
red-zone attempts (QB). `opportunity.py` turns them into per-player-season metrics:
WOPR (`1.5 * target share + 0.7 * air-yards share`), air-yards share (of the team's
quarterback air yards), red-zone target share (of the team's WR/TE/RB red-zone
targets), broken-tackle rate, and QB air yards per attempt, deep-pass rate and
red-zone attempts per game. Shares are clipped to [0, 1] because a traded player is
listed under one team.

`uv run python -m fcc_model.experiments.opportunity_experiment` adds each metric to the shipped
fit and compares on identical held-out pairs, same pre-registered rule as the other
experiments, 16 comparisons:

| Position | Spec        | Gain, 95% CI              | Helps |
| -------- | ----------- | ------------------------- | ----- |
| WR       | WOPR        | **3.1% (0.4 to 5.7)**     | yes   |
| WR       | air share   | **2.4% (0.04 to 4.7)**    | yes   |
| WR       | red-zone    | 0.5% (-1.0 to 2.2)        | no    |
| WR       | broken tkl  | -0.6% (-1.4 to -0.04)     | no    |
| WR       | WOPR+RZ+BRK | 2.3% (-0.7 to 5.3)        | no    |
| TE       | any (5)     | -0.1% to 3.9%, CIs span 0 | no    |
| RB       | any (3)     | -0.5% to -0.2%            | no    |
| QB       | any (3)     | -1.3% to 0.6%             | no    |

Only WR WOPR and WR air share pass, and they are one finding (WOPR contains air
share), with lower bounds barely above zero, out of 16 tests. Red-zone share and
broken-tackle rate add nothing anywhere. Not added to the model or the production
score: the gain at WR is about 0.05 points per game of average error. Consistent with
the age result, WR is the one position where extra signal shows up.

Module: [`opportunity_experiment.py`](../opportunity_experiment.py). Back to the [experiments index](../README.md).
