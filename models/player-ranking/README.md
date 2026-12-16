# Player Ranking Model

Offline workspace for building fantasy player ranking artifacts. **All pipeline steps**
run through Python `fcc` (`npm run data:*` → `uv run fcc …`) — see
[`../README.md`](../README.md) and [`../notebooks/README.md`](../notebooks/README.md).

`data:correlations` reads `player_production_scores.json` from `data:scores`.
After `data:import`, `advanced_player_rows.json` caches advanced report rows so
profiles/correlations can reload without re-reading every CSV.

## Where the data comes from

Season data arrives as FantasyPros CSV exports that you download by hand and
drop into Nextcloud, one folder per season:

```
<source>/2025/FantasyPros_Fantasy_Football_Statistics_QB.csv
<source>/2025/FantasyPros_Fantasy_Football_Advanced_Stats_Report_QB.csv
...
```

Keep the filenames exactly as FantasyPros writes them. The source folder
resolves in this order:

1. `--source <path>` on any script
2. `FANTASYPROS_DATA_DIR` in the environment or `.env`
3. a single auto-detected `~/Library/CloudStorage/Nextcloud-<account>` that
   contains an `NFL Data` folder

Ten reports per season: Statistics for QB, RB, WR, TE, K, and DST, plus the
Advanced Stats Report for QB, RB, WR, and TE. The Statistics and advanced QB
and RB reports are required; advanced WR and TE are optional, since target
share is already in the Statistics export.

Vendor CSVs are licensed for personal, non-commercial use and are never
committed — see `data/raw/README.md`.

## Yearly runbook

Once a season ends, download the six statistics exports (QB, RB, WR, TE, K, DST),
drop them in a new season folder, and run. The four advanced-stats exports are
optional: only the context profiles, correlations and experiments read them, and
when they are missing those stages are skipped:

```
npm run data:check          # validate before importing anything
npm run data:import         # historical_player_seasons.json + advanced_player_rows.json + manifest
npm run data:profiles       # team_oline_profiles.json + team_dline_profiles.json
npm run data:scores         # player_production_scores.json (Python fcc)
npm run data:correlations   # correlations.json (requires scores artifact)
npm run data:weights        # production_weight_validation.json (re-validate before editing models/fcc_model/specs.py)
npm run data:projections    # point_projections.json (calibrated FPTS/G projection + floor/ceiling)
npm run data:promote        # src/data/generated/modelRankings.ts + modelProjections.ts (Sleeper match)
```

Every script takes `--seasons 2024,2025` to narrow the run and `--source` to
point somewhere other than Nextcloud.

`data:scores` also takes `--scoring standard|half_ppr|ppr` (default:
`standard`) or `--scoring-settings <path-to-json>` for a league's actual
Sleeper `scoring_settings`. FantasyPros' ingested FPTS is standard (0-PPR)
scoring — see "How the scores are built" below for why `fantasyPoints` is
_adjusted_ from that trusted value rather than recomputed from scratch, and
why that distinction matters.

`npm run data:check` is the one to run first. It verifies each file exists, is
materialized rather than an online-only Nextcloud placeholder, matches its
recorded column header exactly, and carries a plausible row count. Because
every stat is read by column position, a single inserted column upstream would
otherwise corrupt the whole import silently. The header fingerprints live in
`models/fcc_model/ingest/schema_reports.json`; when FantasyPros does change a layout,
`data:check` names the offending column and you add a new `version` entry
beside the existing one rather than editing it.

## Artifacts

| File                                | Produced by         | Contents                                                                                                                            |
| ----------------------------------- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `historical_player_seasons.json`    | `data:import`       | `HistoricalPlayerSeason[]` for every player-season                                                                                  |
| `ingest_manifest.json`              | `data:import`       | Per-file validation status for the run                                                                                              |
| `advanced_player_rows.json`         | `data:import`       | Parsed advanced QB/RB/WR/TE rows for profiles/correlations                                                                          |
| `team_oline_profiles.json`          | `data:profiles`     | Pass-protection and run-blocking scores, ranks, tiers                                                                               |
| `team_dline_profiles.json`          | `data:profiles`     | Pass-rush and takeaway scores, ranks, tiers                                                                                         |
| `player_production_scores.json`     | `data:scores`       | 0–100 production score per player-season                                                                                            |
| `correlations.json`                 | `data:correlations` | Fitted relationships and the model weights they imply                                                                               |
| `production_weight_validation.json` | `data:weights`      | Per-metric next-season predictive validation and the weights it implies                                                             |
| `point_projections.json`            | `data:projections`  | Calibrated FPTS/G-to-next-season-FPTS/G curve, its validation, and projected FPTS/G + floor/ceiling for the latest season's players |
| `app_promote_match_report.json`     | `data:promote`      | Sleeper ID match status for the promoted cohort                                                                                     |

`data:promote` joins vendor names to Sleeper with generational suffix stripping,
a small alias table in `fcc_model/names.py` (nicknames / stage names), and
a unique name+position match even when the vendor team column lags a trade.

## How the scores are built

**Scoring format.** FantasyPros' ingested `fantasyPoints` is fixed to
standard (0 points/reception) scoring, which may not match the league this
model is actually informing. `data:scores` adjusts it for the requested
format by adding only the _delta_ a rule change makes (e.g.
`receptions * rec_points` for PPR/half-PPR) rather than recomputing the total
from raw stats — a from-scratch recompute does not reliably reproduce
FantasyPros' own FPTS (it matches some player-seasons exactly and misses
others by a few points, likely from an unmodeled per-game bonus mechanic), so
`--scoring standard` stays an exact pass-through of the trusted ingested
value instead of silently drifting from it. See `fcc_model/scoring.py` for the
full explanation and a concrete example of the mismatch.

**Production score.** Each player-season is ranked against its own position
and season on per-game rates, then blended by weight. Percentile ranks rather
than z-scores, so one 2,000-yard rusher can't compress everyone else. Players
below a games threshold are reported but kept out of the percentile pool.

The weights themselves are validated, not hand-picked: `data:weights` joins
every qualified player-season to his own next season and tests whether each
category metric (rushing yards/g, target share, ...) explains variance in
that NEXT season beyond what fantasy points per game already does, using
leave-one-transition-out cross-validation gated the same way `data:correlations`
gates its relationships. The real result is a genuine surprise — FPTS/G alone
already captures 97–99.5% of a position's next-season predictive power, and
no category metric adds more than a couple percentage points beyond it.
Target share is the standout exception for WR/TE, consistent with usage
being "stickier" than results in standard fantasy-analytics practice. See
`models/fcc_model/weights.py` for the full method, including
why it tests each metric's _incremental_ value (does it explain what FPTS/G
gets wrong) rather than a 1-vs-1 contest against FPTS/G, which would
understate metrics that are simply correlated with FPTS/G itself.

**Point projections.** `data:projections` turns a season's points per game
into a forward point value: it joins every qualified player-season to his own
next season, fits a single linear curve (`FPTS/G -> FPTS/G next season`) per
position, and validates it
with the same leave-one-transition-out CV and trusted gate as the sections
above. Floor and ceiling come from the 20th/80th percentile of real
out-of-fold residuals (an empirical ~60% band grounded in this exact
calibration's actual historical misses, not an assumed distribution), and
the calibrated rate scales to a season-total `projectedPoints` by a flat
17-game assumption — not availability-adjusted, matching this model's
"rates, not totals" philosophy elsewhere.

This is a deliberate, narrow scope decision, not an oversight: the model
stays a validated grading/ranking tool with a point-value bridge on top,
_not_ a full rate × volume × adjustment projection engine. It does not
project forward opportunity (snaps, targets, team pace, Vegas totals) or
vary by week/matchup — see issue #43 for the reasoning and the explicitly
out-of-scope list.

**Line profiles.** FantasyPros publishes no line grades, so both scales are
proxies from the advanced reports. Pass protection is the inverted pressure
rate across a team's quarterbacks (sacks plus knockdowns plus hurries per
dropback). Run blocking is rushing yards _before_ contact per attempt — yards
after contact belong to the runner, so excluding them keeps the line from
getting credit for a back who breaks tackles. Pass rush is team sacks.

**Correlations.** Three relationships on the shared 0–100 scale: line to
quarterback, quarterback to lead receiver, run blocking to lead back. Each is
fitted by ordinary least squares and validated by holding out one season at a
time. A relationship earns a model weight only if it beats a predict-the-
average baseline in a majority of those folds _and_ gains ground on average;
the weight it earns is the share of variance it explains, with the remainder
assigned to the player's own history.

Two caveats are recorded in the artifact itself. The pass-protection proxy is
derived from quarterback pressure data, so a quick-release passer flatters his
own line and that fit is an upper bound. Run blocking comes entirely from
running back carries, so it is a confound-free lower bound.

## Does line and QB context improve projections?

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

## How good is the shipped projection, and can history improve it?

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

## Opportunity metrics (#39)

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

## Vegas implied totals (#41)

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

## Age experiment (gates #40)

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

## Global rank is value over replacement

The exported `rank` used to sort raw projected points across positions, so QBs
filled the top 24 and kickers reached the top 50. It now sorts value over
replacement (VOR): points minus the points of the best non-starter at that
position in a reference league (12 teams; QB1 RB2 WR2 TE1 K1 DEF1 plus one
FLEX filled greedily by the best leftover RB/WR/TE). Ties break on production
score, position rank, then player id. `positionRank` and `tier` are unchanged.

The app does not trust that one reference league. `src/domain/replacementLevel.ts`
recomputes replacement levels from the live league's team count and roster slots
(including FLEX and SUPER_FLEX), and the draft value score uses points above
that level. K and DEF have no projections, so they depend on the VOR rank term
alone. On the 2025 export, a standard 12-team board's top 60 went from
QB 41 / RB 15 / WR 4 / TE 0 to RB 30 / WR 18 / QB 7 / TE 5.

## Floor/ceiling band validation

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

## FantasyPros API access

There is also an official REST API (`api.fantasypros.com`), but its free tier
caps `players` and `player-points` at 10 records per request
(`public_api_limited: true`), which is why historical data comes from the CSV
exports instead. The uncapped `consensus-rankings` endpoint is still useful
for current-season expert consensus and ADP context:

1. Request a free key at <https://secure.fantasypros.com/api-keys/request/>
2. Copy `.env.example` (repo root) to `.env` and set `FANTASYPROS_API_KEY`.
3. Run `npm run data:fetch -- --season 2025` (`uv run fcc fetch`), which
   writes gitignored snapshots under `data/raw/fantasypros/<season>/`.

## On PFF

PFF publishes line rankings but has no API, and its Terms of Use prohibit
scraping and automated extraction. It also isn't needed: the advanced exports
already supply pass-protection, run-blocking, and pass-rush proxies for every
season we have. If you ever want PFF grades in the model, copy them in by hand
under `data/raw/pff/<season>-*.md`.

## nflverse as a player-season source

`uv run fcc fetch-nflverse --seasons 2021,2022,2023,2024,2025 --compare` pulls regular
season player totals through `nflreadpy` (the official nflverse Python package; free,
no key) and writes `data/model/historical_player_seasons_nflverse.json`, the same
records the FantasyPros importer produces plus a stable `playerId` (gsis id, which
Sleeper also carries). The pipeline does not read this file yet; `--compare` is the
check to run before switching.

Scoring: nflverse `fantasy_points` charges 2 per interception, FantasyPros charges 1
(fitted from the data: 4.0 per passing TD, -1 per INT, -2 per lost fumble, nothing
else differs). One point per interception is added back, after which nflverse matches
FantasyPros to a mean absolute difference of 0.02 to 0.37 season points per position
(2021-2025), and the FantasyPros top-N (QB 24, RB 48, WR 60, TE 24) is reproduced
almost exactly (every QB, RB and TE top-N matches except one RB in 2022; WR misses at
most 1). A few large single-player gaps remain (for example a 31-point RB difference in 2022) and have not been traced. Names are compared without Jr./Sr./III suffixes.

Not covered: kickers (nflverse reports no fantasy points for them) and team defenses
(a separate team file). Those stay on FantasyPros until their own adapters exist.

### Twenty seasons of history (`long_history`)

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

### Source decision: nflverse vs FantasyPros (`source_experiment`)

`uv run python -m fcc_model.experiments.source_experiment` tests whether nflverse can replace
FantasyPros as the model's source. The rule was written in the module docstring before
the first run. The test set is the four held-out 2021-2025 transitions, restricted to
players present in both sources, with each arm scored against both sources' "actual".

**Verdict under the pre-registered rule: keep FantasyPros.**

- **Numbers agree.** Per season, matched-player points per game correlate 0.998-0.999
  and differ by 0.07-0.19 on average (passes).
- **Coverage fails.** nflverse has a row for 95-97% of FantasyPros' qualified skill
  player-seasons; the bar was 98%. The misses are mostly fullbacks (nflverse labels
  them FB) and name or position-label differences (Hollywood Brown, Connor Heyward).
- **Not non-inferior at RB, WR, TE.** With the same model, the nflverse five-season
  fit is 1.7% (RB), 0.9% (WR) worse than the FantasyPros fit on nflverse actuals, and
  2.0% (RB), 1.4% (WR), 2.9% (TE) worse on FantasyPros actuals, with intervals
  excluding zero for RB under both truths. QB and TE (nflverse truth) are level. The
  FantasyPros table has about 10% more RB/WR/TE training pairs, with lower average
  points per game, so the difference looks like the player pool, not point values.
- **Long history hurts.** Fitting on 2006-2025 instead of 2021-2025 raises pooled MAE by
  2.3% (interval 1.4 to 3.3 worse); an honest past-only fit is slightly worse still.
  Post-hoc, MAE rises steadily with the window at RB, WR and TE (RB 2.50 within 3
  seasons, 2.58 with all), so recent seasons carry the signal.

What would change the verdict: a fullback/position-label crosswalk and a qualification
rule that matches FantasyPros' pool, then re-running; and any use of the long history
needs recency weighting, not a longer window. Nothing was shipped.

### Expected-points luck correction (`xfp_experiment`)

`uv run python -m fcc_model.experiments.xfp_experiment` tests whether season expected points per
game (ffopportunity, from usage) improve the shipped projection. Points use one fixed
formula on actual and expected stats (fumbles excluded). The rule was written before the
first run: a feature must win at least 75% of folds, cut MAE by at least 1%, and have a
95% interval above zero, in BOTH the FantasyPros table (2021-2025, 4 folds) and nflverse
2006-2025 (19 folds).

**Result: nothing ships.** Adding xFP to the shipped fit (`fppg + xfp`):

| Position | FantasyPros 2021-25 | nflverse 2006-25    |
| -------- | ------------------- | ------------------- |
| QB       | +2.6% (-2.7 to 7.9) | +0.2% (-1.1 to 1.5) |
| RB       | -0.1% (-1.7 to 1.4) | +0.4% (-0.2 to 0.9) |
| WR       | +2.3% (-0.5 to 5.1) | +0.9% (0.1 to 1.6)  |
| TE       | +0.7% (-1.5 to 3.0) | +1.2% (0.0 to 2.3)  |

Replacing actual points with xFP alone is worse everywhere on the long table (3-5%).
The direction is right at WR and TE and the long-table intervals just clear zero, but the
gains are under the 1% bar there, so this is weak evidence of a small effect, not a
finding. Nothing was shipped. `xfp_ppg` stays useful as a descriptive Film Room number
(points over expected), which is how waiver signals already use it.

### Games played (`games_experiment`)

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
Nothing is shipped yet: wiring it in means changing `ASSUMED_GAMES` use in `projections.py`
and carrying expected games and a games-based floor into the export (a schema bump).

### Team and player share signals (`team_share_experiment`)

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
