# Data pipeline design (model plane → web plane)

This document describes the **target** shape of the offline pipeline: ingest vendor data, build model artifacts, and export a small, typed **frontend state** the React app imports at build time.

**Today:** `fcc build` / `npm run data:build` runs the full model chain and writes `pipeline_manifest.json`. `fcc promote` also writes `modelManifest.ts`. Optional flags: `--skip-import`, `--force-import`, `--precheck`, `--promote`.

**Gates:** `fcc build` finishes by evaluating the promotion gates (`runbook.evaluate_build_gates`), records them in `pipeline_manifest.json` and exits 1 if any fail. `fcc gates` re-checks the artifacts on disk without rebuilding. Granular `fcc` subcommands remain for debugging.

Implementation tracking: treat this file as the spec; close related GitHub issues when each section is implemented and tested.

---

## Three planes

| Plane                | Where                                                            | In git?                        | Consumers                                                   |
| -------------------- | ---------------------------------------------------------------- | ------------------------------ | ----------------------------------------------------------- |
| **Vendor / acquire** | Nextcloud CSV folders; optional `data/raw/fantasypros/` from API | No                             | `fcc check` / `import` (and optional `fetch`)               |
| **Model workspace**  | `data/model/*.json`                                              | No (gitignored)                | Notebooks, gates, debugging                                 |
| **App export**       | `src/data/generated/*.ts`                                        | Yes (after deliberate promote) | `src/data/defaultInputs.ts` → Draft Room, Locker Room, etc. |

The Vite app must **not** read `data/model/`. It only sees the export plane via `defaultInputs`.

```mermaid
flowchart LR
  subgraph vendor [Vendor]
    CSV[Nextcloud CSVs]
    RAW[Optional API snapshots]
  end

  subgraph model [Model workspace gitignored]
    ING[Ingest artifacts]
    DER[Derived artifacts]
  end

  subgraph app [Web plane committed]
    GEN[src/data/generated]
    UI[React modules]
  end

  CSV -->|check import| ING
  RAW -->|fetch| ING
  ING -->|profiles scores correlations weights projections| DER
  DER -->|promote| GEN
  GEN --> defaultInputs --> UI
```

---

## Four phases

| Phase          | Goal                                                    | CLI (current)                                                                                    | Primary outputs                                                                                              |
| -------------- | ------------------------------------------------------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| **1. Acquire** | Optional API snapshots for local experiments            | `fcc fetch`                                                                                      | `data/raw/fantasypros/<season>/*.json`                                                                       |
| **2. Ingest**  | Validate CSV layout, parse normalized rows              | `fcc check` → `fcc import`                                                                       | `historical_player_seasons.json`, `advanced_player_rows.json`, `ingest_manifest.json`                        |
| **3. Model**   | Team features, scores, relationships, fits, projections | `profiles`, `scores`, `correlations`, `weights`, `projections` (partially grouped in `pipeline`) | See [artifact inventory](#artifact-inventory)                                                                |
| **4. Export**  | Join Sleeper IDs, shrink to UI types                    | `fcc promote`                                                                                    | `modelRankings.ts`, `modelProjections.ts`, `modelNotes.ts`; optional `app_promote_match_report.json` (local) |

### Canonical order (dependencies)

```
import → profiles → scores → correlations → weights → projections → promote
```

- **profiles** — needs ingest (`players` + `advanced` rows).
- **correlations** — needs **scores** + advanced rows.
- **weights / projections** — need **historical** import + scores (today’s `pipeline` slice).
- **promote** — needs **scores** + **projections** for `--season` (target cohort).

Granular subcommands stay for debugging; the default yearly path should be one driver command.

---

## Target operator UX

```sh
uv run fcc build \
  --seasons 2021,2022,2023,2024,2025 \
  --season 2025 \
  --scoring standard \
  --promote \
  [--refresh-sleeper] \
  [--source "$FANTASYPROS_DATA_DIR"]
```

```sh
# npm wrapper (target)
npm run data:build -- --seasons 2021,2022,2023,2024,2025 --season 2025 --promote
```

Behavior:

- Run phases in order; **fail fast** on ingest errors unless import was run earlier with valid artifacts (`load_model_season_data` may read cached JSON).
- Reuse one **`SeasonModelConfig`** (`fcc_model.config`) for seasons, target season, scoring, source.
- Optional flags: skip ingest if artifacts are fresh; `--gate-only` to validate without rewrite; `--dry-run` for notebooks.

**Today**, run the same chain manually — see [models/notebooks/README.md](notebooks/README.md) and [player-ranking/README.md](player-ranking/README.md).

---

## Artifact inventory

Authoritative list for gates: `fcc_model.artifacts.PIPELINE_ARTIFACTS`.

| File                                | Phase          | Role                                              |
| ----------------------------------- | -------------- | ------------------------------------------------- |
| `historical_player_seasons.json`    | Ingest         | Normalized player-season statistics               |
| `advanced_player_rows.json`         | Ingest         | Advanced QB/RB/WR/TE rows (profiles/correlations) |
| `ingest_manifest.json`              | Ingest         | Per-file validation summary                       |
| `team_oline_profiles.json`          | Model          | O-line proxy scores                               |
| `team_dline_profiles.json`          | Model          | D-line proxy scores                               |
| `player_production_scores.json`     | Model          | 0–100 production scores                           |
| `correlations.json`                 | Model          | Line ↔ player fits and position weights           |
| `production_weight_validation.json` | Model          | Metric validation for `specs.py` weights          |
| `point_projections.json`            | Model          | Calibrated FPTS/G + floor/ceiling                 |
| `app_promote_match_report.json`     | Export (local) | Sleeper match log                                 |

---

## Pipeline manifest (target)

Write **`data/model/pipeline_manifest.json`** at the end of a successful `build`, aggregating:

- `targetSeason`, `seasons[]`, `scoring`
- `generatedAt`, ingest `source` (from `ingest_manifest`)
- Per step: artifact name, relative path, optional checksum or mtime, record counts
- Export block: `promote` matched / ambiguous / unmatched, Sleeper cache origin
- `exportSchemaVersion` — bump when `Ranking` / `Projection` shapes change

Uses:

- Notebooks and `fcc_model.runbook` gates read **one** file instead of hunting nine paths.
- Future UI banner: “Rankings for 2025, built &lt;date&gt;” from a tiny committed stub (see below).

---

## Export contract (frontend state)

**Rules**

1. Only **`fcc promote`** writes under `src/data/generated/`.
2. Serialize to types in `src/domain/types.ts` (`Ranking`, `Projection`, `PlayerNote`).
3. App code imports **`src/data/defaultInputs.ts`** only — not generated files directly (keeps a single facade).

**Current files**

- `modelRankings.ts` — cohort rankings for the target season (Sleeper `player_id` when matched).
- `modelProjections.ts` — projected FPTS/G (+ floor/ceiling where present).
- `modelNotes.ts` — placeholder array; extend when note promotion exists.

**Target addition**

- `modelManifest.ts` (or JSON) — `targetSeason`, `generatedAt`, `unmatchedCount`, `exportSchemaVersion` for UI and CI.

**Optional later**

- Single `modelBundle.json` imported by Vite if TS bundles grow large. Not required while promote output stays moderate.

**Promotion policy**

- Do not commit bulk hand-edits to generated files; regenerate via `build` + `promote` (issues #34 / #35).
- Never commit `data/model/` or vendor CSVs.

---

## Quality gates (target)

Run at end of `build` (or `build --gate-only`):

| Gate                                               | Source                                    |
| -------------------------------------------------- | ----------------------------------------- |
| Required artifacts present                         | `pipeline_inventory()`                    |
| Config seasons align with scores/projections       | `seasons_aligned()`                       |
| Projection fits trusted per position               | `evaluate_artifact_gates()`               |
| Promote unmatched within budget                    | `SeasonModelConfig.max_unmatched_promote` |
| Optional: re-`check` source when `--source` passed | Stale CSV vs cached import                |

Failures should be non-zero exit with a short summary (notebook cells can call the same helpers).

---

## Implementation roadmap

Small, reviewable steps:

1. **`fcc_model/pipeline_stages.py`** — pure stage functions (`stage_import`, `stage_profiles`, … `stage_promote`); logging in CLI only.
2. **`run_build(config, *, promote, refresh_sleeper, …)`** — call stages in canonical order.
3. **`fcc build` + `npm run data:build`** — document as default; keep granular `data:*` scripts.
4. **`write_pipeline_manifest()`** — after successful build.
5. **Promote emits `modelManifest.ts`** — minimal fields for the app.
6. **Update runbooks** — yearly flow = `data:build` → `npm run test` / `build` → commit `src/data/generated`.

### Typed boundaries (done)

- **`schemas.py`** — `StageResult`, `IngestSource`, `ExportMeta`, `PipelineManifest` (camelCase on disk, snake_case in Python).
- **`artifact_schemas.py`** — a Pydantic contract per `data/model/*.json` artifact plus the committed ingest schema bundle. `io.py` validates on every write (before touching disk) and read; payloads are never rewritten, so output stays byte-identical.
- **`row_schemas.py`** — strict row models for importer output (`HistoricalPlayerSeason`, `AdvancedPlayerRow`). `ingest/parse.py` validates every parsed row and raises `IngestRowError` with season/position/row context; `ingest/load.py` turns that into an import validation error. Non-core statistics columns (kicker/DST) are routed to the open `stats` dict; advanced rows reject unmapped columns.
- **Synthetic end-to-end test** — `tests/synthetic_source.py` generates deterministic CSVs from the real column contract (no vendor data), and `tests/test_pipeline_smoke.py` runs `fcc build` against them in a subprocess with `FCC_DATA_MODEL` redirecting artifacts to a temp dir. CI runs it with the rest of pytest.
- **`config.SeasonModelConfig`** — validated config (known scoring mode, ≥1 season).
- **`pipeline.BuildRun`** — owns the stage list and shared context for one run; `run_build()` is a thin wrapper.
- The numeric core (`stats`, `scores`, `weights`, `profiles`, `projections`) stays plain functions over dicts so Node parity is exact. Adding a field means updating the model in `artifact_schemas.py`; unknown keys fail loudly.

---

## Yearly checklist (target)

1. Download FantasyPros CSVs into Nextcloud (`<source>/<season>/…`).
2. `npm run data:build -- --seasons … --season <target> --promote [--refresh-sleeper]`
3. Review gates / `app_promote_match_report.json` locally.
4. `npm run lint && npm run test && npm run build`
5. Commit only `src/data/generated` (and manifest stub if added).

---

## Related docs

- [models/README.md](README.md) — layout and setup
- [notebooks/README.md](notebooks/README.md) — Jupyter + current CLI table
- [player-ranking/README.md](player-ranking/README.md) — methods and artifact semantics
- [data/model/README.md](../data/model/README.md) — gitignored artifact folder
- [fcc_model/ingest/README.md](fcc_model/ingest/README.md) — CSV schema contract (`schema_reports.json`)
