# Vegas implied totals (#41)

`uv run fcc fetch-games --seasons 2021,2022,2023,2024,2025` downloads the free
nflverse `schedules` release `games.csv` (updated daily in season; closing spread and total for every game, no API key),
caches it under `data/raw/nflverse/` (gitignored like every vendor snapshot), and
writes `data/model/team_implied_totals.json`: 32 teams per season with the average and
the week-1 implied team total (`home = (total + spread) / 2`, `away = (total - spread)
/ 2`; nflverse `JAX` and `LA` map to FantasyPros `JAC` and `LAR`). Attribute the
nflverse project and check its current license terms before redistributing lines; the
file is not committed. This replaces the paid odds feed the issue assumed, with one
limit: lines are only posted close to kickoff, so there are no true preseason totals
(those need season win totals).

`uv run python -m fcc_model.experiments.vegas_experiment` tests two signals separately and
together against the shipped fit (same held-out rule as the other experiments, 12
comparisons): `lagged` (the team's average implied total in the season predicted
from) and `week1` (the next-season team's week-1 total, a preseason proxy only usable
days before kickoff).

| Position | Lagged            | Week 1             | Both              |
| -------- | ----------------- | ------------------ | ----------------- |
| QB       | -3.2% (-6.4, 0.0) | 0.8% (-3.5, 4.9)   | -2.5% (-6.9, 2.3) |
| RB       | 0.6% (-0.7, 1.8)  | -0.3% (-0.6, 0.0)  | 0.1% (-1.3, 1.6)  |
| WR       | -0.1% (-0.5, 0.3) | -0.6% (-1.0, -0.1) | -0.5% (-1.0, 0.0) |
| TE       | -0.3% (-0.7, 0.2) | -0.4% (-1.2, 0.3)  | -0.6% (-1.6, 0.3) |

No comparison passes, and most estimates are slightly negative: points per game
already carries the team context the line prices (including the QB effect the issue
expected), and one week-1 game adds opponent and venue noise. Not added to the model.
The artifact and fetch command stay so a preseason win-total source can be tested
the same way.

Module: [`vegas_experiment.py`](../vegas_experiment.py). Back to the [experiments index](../README.md).
