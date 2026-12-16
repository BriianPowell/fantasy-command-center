# Games played (`games_experiment`)

The shipped projection is points per game times 17 for everyone, and the floor and
ceiling use the same 17, so injury risk is not in the numbers.
`uv run python -m fcc_model.experiments.games_experiment` tests projecting games instead, on nflverse
2006-2025 (games are counted facts, so the source-swap findings do not apply), for players
with at least 6 games in season N who also appear in N+1. Score: error on next-season
total points, leave-one-transition-out over 19 transitions, with the rate model held fixed.
Rule (pre-registered): beat the reference in at least 75% of transitions, cut MAE by at
least 1%, interval above zero.

**Result: it passes at every position.** Against "17 games for everyone", total-points MAE
falls by 20-23% (QB), 15-16% (RB), 14% (WR) and 19-20% (TE) with the availability-history
model, winning 19 of 19 transitions. Games MAE falls from about 5 to 3.4-3.9.

The 17-game reference is weak, so a post-hoc check compares upward (descriptive only):

- History beats a flat position-average games number by 18% (QB), 2.8% (RB), 4.5% (WR) and
  6.6% (TE), so most of the gain at RB and WR is just dropping the assumption that everyone
  plays 17. The flat average plays roughly 13 games.
- Age adds under 0.6% on top of history and fails the bar at every position, so it is left
  out.

Caveats. 16-22% of qualified players have no stats at all the next season (injured all year,
retired, cut) and are not in the sample, so true bust risk is higher than the fitted games.
**Shipped** as `fcc games-model` (`games_model.py`): one line per position from last
season's availability to next season's games, fitted on nflverse, with the history and age
terms left out (they add 0-3% and need data the FantasyPros table lacks at projection
time). Projected totals, floor and ceiling use expected games (the per-game band is
unchanged, so the band does not yet include games risk), and the export carries `games`
(schema version 2).

Module: [`games_experiment.py`](../games_experiment.py). Back to the [experiments index](../README.md).
