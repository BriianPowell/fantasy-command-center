# Experiments

Each module asks one question about the projection model and answers it with a
leave-one-transition-out backtest, a pooled-error bootstrap, and a decision rule written
in the module docstring **before** the first run. Nothing in this folder is imported by
the shipped pipeline (`pipeline.py`, `projections.py`, `promote.py`); experiments import
from the pipeline, never the other way. Each module links to a short write-up with the full tables in [`results/`](results/). The
ranking model's runbook is [`models/player-ranking/README.md`](../../player-ranking/README.md).

Run any of them from the repo root:

```sh
uv run python -m fcc_model.experiments.<module>
uv run pytest models/fcc_model/tests/experiments -q
```

## Index

| Module                                                         | Question                                                                      | Result                                                                           | Shipped?                               |
| -------------------------------------------------------------- | ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | -------------------------------------- |
| [`history_experiment`](results/history.md)                     | Does the fit beat persistence, and does history, TD rate or opportunity help? | Raw points per game beats the old rank-scaled score; nothing else clears the bar | Yes: fit on raw points per game        |
| [`context_experiment`](results/context.md)                     | Do line and QB context improve projections (#33)?                             | No                                                                               | No                                     |
| [`opportunity_experiment`](results/opportunity.md)             | Do WOPR, red-zone share, break rate help (#39)?                               | Only WR WOPR and air share, barely                                               | No                                     |
| [`vegas_experiment`](results/vegas.md)                         | Do implied team totals help (#41)?                                            | No                                                                               | No (fetch command kept)                |
| [`age_experiment`](results/age.md)                             | Does age help (#40)?                                                          | WR only                                                                          | No                                     |
| [`band_experiment`](results/band.md)                           | Is the floor/ceiling band calibrated?                                         | Too wide when low, too narrow when high                                          | Yes: power-law spread (#46)            |
| [`long_history_experiment`](results/long-history.md)           | Do age and a second season help on 20 seasons of nflverse?                    | Some WR and second-season signal, none pass the strict rule                      | No                                     |
| [`source_experiment`](results/source.md)                       | Can nflverse replace FantasyPros as the source?                               | No: coverage 95-97%, RB/WR/TE 1-3% worse, long history hurts                     | No                                     |
| [`xfp_experiment`](results/xfp.md)                             | Does an expected-points luck correction help?                                 | Under 1% at WR/TE, nothing ships                                                 | No                                     |
| [`games_experiment`](results/games.md)                         | Does projecting games played beat assuming 17?                                | Yes at every position (14-23% on total points)                                   | Yes: expected games (`games_model.py`) |
| [`team_share_experiment`](results/team-share.md)               | Do team point share, player share and trend help?                             | One pass in 12 (QB trend); team share does nothing                               | No                                     |
| [`games_calibration_experiment`](results/games-calibration.md) | Is the games line too harsh after a short season?                             | No: bias within about 1 game; only QB history helps, one fold short              | No                                     |

## Conventions

- **Pre-register.** State the pass rule (folds won, minimum gain, interval) in the
  docstring before running. Anything added after seeing results goes in a labelled
  post-hoc section and is descriptive only.
- **Same rows for both arms.** A comparison scores reference and challenger on identical
  held-out pairs.
- **Shared helpers live in `harness.py`.** `season_table` and `build_pairs` make N -> N+1
  pairs, `ols` and `compare` score a reference against a challenger on identical
  held-out transitions, and `bootstrap_gain_pct` gives the pooled gain with a 95%
  interval. `compare` applies the original rule (folds - 1 wins); an experiment with a
  different rule recomputes `helps` from the fields it returns. New experiments should
  reuse the harness rather than copy it.
- **No ignores.** Ruff runs on this folder with no `noqa` or per-file ignores.
- **Tests.** Each module has a test in `tests/experiments/`; `test_harness.py` checks the shared
  machinery detects a planted effect and rejects noise.
