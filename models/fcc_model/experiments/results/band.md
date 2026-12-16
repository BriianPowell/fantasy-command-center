# Floor/ceiling band validation

`uv run python -m fcc_model.experiments.band_experiment` re-estimates the band offsets on
each held-out transition from the other seasons only (inner leave-one-transition-out
residuals), then measures how often next season's points per game land inside the
nominal 60% band (20% below the floor, 20% above the ceiling).

Before the change, pooled coverage was right: 58.4% QB, 59.8% RB, 59.5% WR, 60.3% TE, with each tail
near 20%. Within a position it is not. The shipped constant offset ignores that
spread grows with projected level at RB/WR/TE (rank correlation of absolute error
with the projection 0.27 to 0.35; top-third spread 1.5 to 1.9 times the bottom
third). Coverage by projected-level third (low / mid / high):

| Position | Constant (shipped) | Proportional | Scaled (post-hoc) |
| -------- | ------------------ | ------------ | ----------------- |
| QB       | 48 / 61 / 67       | 40 / 61 / 76 | 64 / 66 / 52      |
| RB       | 82 / 48 / 49       | 38 / 64 / 80 | 72 / 50 / 57      |
| WR       | 76 / 54 / 48       | 35 / 62 / 82 | 65 / 55 / 60      |
| TE       | 82 / 55 / 44       | 36 / 60 / 77 | 71 / 52 / 57      |

So low projections get bands that are too wide and high projections bands that are
too narrow: a top-third RB/WR/TE ceiling is exceeded about half again as often as
claimed. A proportional band overshoots the other way, so spread grows with level
but less than proportionally. The scaled variant (spread modelled as linear in the
prediction, chosen after seeing those results) passes the pre-registered rule at QB
and WR and misses at RB and TE only on the lowest third (72% and 71% against a 70%
limit). QB spread actually shrinks with level (rank correlation -0.13) and QB has
only 125 pairs, so that fit is the least certain.

**Shipped (issue #46).** The band `fcc` writes (`bands.py`) is now a power-law
spread. The first scaled attempt (spread linear in the prediction) still over-covered
the lowest third at RB and TE (72% and 71%), so the shipped version models spread as
`a * pred^k` (a post-hoc choice, again picked after seeing results). Each position's
artifact carries `band` (`spreadScale`, `spreadExponent`, `floorZ`, `ceilingZ`)
instead of constant `floorOffset` and `ceilingOffset`, plus `bandCoverage`
(held-out coverage, tails and coverage by level third). A player's floor and ceiling
are the projection plus `floorZ` / `ceilingZ` times that player's modelled spread.
The build gates fail if pooled held-out coverage at any position leaves 50-70%
(nominal 60%).

Held-out coverage by projected-level third (low / mid / high), linear vs shipped:

| Position | Pooled (shipped) | Linear spread | Power spread (shipped) |
| -------- | ---------------- | ------------- | ---------------------- |
| QB       | 57.6             | 64 / 66 / 52  | 55 / 63 / 55           |
| RB       | 59.5             | 72 / 50 / 57  | 65 / 56 / 58           |
| WR       | 60.0             | 65 / 55 / 60  | 63 / 56 / 60           |
| TE       | 59.6             | 71 / 52 / 57  | 68 / 53 / 58           |

The pre-registered rule now passes at all four positions. The lowest third still
over-covers by 3 to 8 points; low projections are mostly bench and fringe players
whose downside is bounded near zero, so that residual looks structural. A variant
with separate downside and upside spreads did no better and was not shipped. The gain
over the linear spread is a few points on five seasons, so treat it as modest.

Module: [`band_experiment.py`](../band_experiment.py). Back to the [experiments index](../README.md).
