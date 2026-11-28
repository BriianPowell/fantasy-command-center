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

Once a season ends, download the ten exports, drop them in a new season
folder, and run:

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

| File                                | Produced by         | Contents                                                                                                                          |
| ----------------------------------- | ------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `historical_player_seasons.json`    | `data:import`       | `HistoricalPlayerSeason[]` for every player-season                                                                                |
| `ingest_manifest.json`              | `data:import`       | Per-file validation status for the run                                                                                            |
| `advanced_player_rows.json`         | `data:import`       | Parsed advanced QB/RB/WR/TE rows for profiles/correlations                                                                        |
| `team_oline_profiles.json`          | `data:profiles`     | Pass-protection and run-blocking scores, ranks, tiers                                                                             |
| `team_dline_profiles.json`          | `data:profiles`     | Pass-rush and takeaway scores, ranks, tiers                                                                                       |
| `player_production_scores.json`     | `data:scores`       | 0–100 production score per player-season                                                                                          |
| `correlations.json`                 | `data:correlations` | Fitted relationships and the model weights they imply                                                                             |
| `production_weight_validation.json` | `data:weights`      | Per-metric next-season predictive validation and the weights it implies                                                           |
| `point_projections.json`            | `data:projections`  | Calibrated production-score-to-FPTS/G curve, its validation, and projected FPTS/G + floor/ceiling for the latest season's players |
| `app_promote_match_report.json`     | `data:promote`      | Sleeper ID match status for the promoted cohort                                                                                   |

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

**Point projections.** `data:projections` calibrates the 0–100 production
score into an actual forward point value: it joins every qualified
player-season to his own next season, fits a single linear curve
(`productionScore -> FPTS/G next season`) per position, and validates it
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
