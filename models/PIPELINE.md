# Data pipeline (model plane → web plane)

The offline pipeline ingests vendor data, builds model artifacts, and exports a small typed state the React app imports at build time. It is Python-only (`fcc`, run through `uv`); the web plane is Node and only ever sees the exported files.

One command runs it all:

```sh
uv run fcc build --seasons 2021,2022,2023,2024,2025 --season 2025 --promote
# or: npm run data:build -- --seasons 2021,2022,2023,2024,2025 --season 2025 --promote
```

---

## Three planes

| Plane               | Where                                                         | In git?                          | Written by                                        | Read by                                                     |
| ------------------- | ------------------------------------------------------------- | -------------------------------- | ------------------------------------------------- | ----------------------------------------------------------- |
| **Vendor**          | FantasyPros CSV folders (`FANTASYPROS_DATA_DIR`), `data/raw/` | No                               | You (download), optional `fcc fetch`              | `fcc check`, `fcc import`                                   |
| **Model workspace** | `data/model/*.json`                                           | No (gitignored)                  | `fcc import` … `fcc projections` (all of `build`) | Notebooks, gates, promote                                   |
| **App export**      | `src/data/generated/*.ts`                                     | Yes (after a deliberate promote) | `fcc promote` (or `build --promote`) only         | `src/data/defaultInputs.ts` → Draft Room, Locker Room, etc. |

The Vite app never reads `data/model/`, and app code imports `defaultInputs.ts` only, never `generated/` directly (single facade).

```mermaid
flowchart LR
  subgraph vendor [Vendor]
    CSV[FantasyPros CSVs]
    RAW[Optional API snapshots]
  end
  subgraph model [Model workspace - gitignored]
    ING[Ingest artifacts]
    DER[Derived artifacts]
  end
  subgraph app [App export - committed]
    GEN[src/data/generated]
    UI[React modules]
  end
  CSV -->|check, import| ING
  RAW -->|fetch| ING
  ING -->|profiles, scores, correlations, weights, projections| DER
  DER -->|promote + prettier| GEN
  GEN --> defaultInputs --> UI
```

---

## Stages

`fcc build` runs these in order and writes `data/model/pipeline_manifest.json`:

```
import → profiles → scores → correlations → weights → projections → [promote] → gates
```

| Stage            | Plane crossing     | Needs                                                                                                  | Output                                                                                                                                                                     |
| ---------------- | ------------------ | ------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **import**       | vendor → workspace | CSVs (validated against `ingest/schema_reports.json`)                                                  | `historical_player_seasons.json`, `advanced_player_rows.json`, `ingest_manifest.json`                                                                                      |
| **profiles**     | workspace          | advanced rows (skipped when none imported)                                                             | `team_oline_profiles.json`, `team_dline_profiles.json`                                                                                                                     |
| **scores**       | workspace          | historical import                                                                                      | `player_production_scores.json`                                                                                                                                            |
| **correlations** | workspace          | scores + advanced rows (skipped when none imported)                                                    | `correlations.json`                                                                                                                                                        |
| **weights**      | workspace          | historical import + scores                                                                             | `production_weight_validation.json`                                                                                                                                        |
| **projections**  | workspace          | historical import + scores; `games_model.json` if present (`fcc games-model`, not part of `fcc build`) | `point_projections.json`                                                                                                                                                   |
| **promote**      | workspace → export | scores + projections, Sleeper cache                                                                    | `modelRankings.ts`, `modelProjections.ts`, `modelNotes.ts`, `modelManifest.ts`, local `app_promote_match_report.json`; the TS files are formatted with the repo's prettier |
| **gates**        | checks all of it   | artifacts on disk                                                                                      | recorded in `pipeline_manifest.json`; exit code 1 if any fail                                                                                                              |

Flags: `--promote`, `--refresh-sleeper`, `--skip-import` (reuse the cached ingest), `--force-import` (import despite validation errors), `--precheck` (run `fcc check` first), `--scoring standard|half_ppr|ppr`, `--source <dir>`.

Granular commands (`fetch`, `check`, `import`, `profiles`, `scores`, `correlations`, `weights`, `games-model`, `projections`, `promote`) exist for debugging. `fcc gates` re-checks the artifacts already on disk without rebuilding.

Fail-fast rules:

- Ingest errors (header drift, unparseable rows) abort before any artifact is written.
- A failed gate does not delete artifacts, but the command exits 1 and the manifest records which gate failed.
- Promote fails loudly if Node tooling is missing, since unformatted generated files would break `npm run format:check`.

---

## Quality gates

Run at the end of every `fcc build` (`runbook.evaluate_build_gates`) and by `fcc gates`:

| Gate                                                                 | Source                                                |
| -------------------------------------------------------------------- | ----------------------------------------------------- |
| Required artifacts present (advanced-report artifacts are optional)  | `artifacts.PIPELINE_ARTIFACTS`                        |
| Target season in scores; config seasons match scores and projections | `runbook.evaluate_artifact_gates`                     |
| Projection fit trusted per position (QB/RB/WR/TE)                    | cross-validated improvement over the baseline         |
| Match report season matches target                                   | `runbook.evaluate_promote_gates` (only after promote) |
| Unmatched Sleeper players within budget                              | `SeasonModelConfig.max_unmatched_promote`             |
| Generated TS files present                                           | `runbook.generated_export_gate`                       |

Promote-related gates run only when a promote happened (or a match report exists on disk).

---

## Export contract

1. Only promote writes under `src/data/generated/`. Never hand-edit those files.
2. Serialized shapes follow `src/domain/types.ts` (`Ranking`, `Projection`, `PlayerNote`).
3. Files: `modelRankings.ts` (target-season cohort, Sleeper `player_id` when matched), `modelProjections.ts` (season points, floor/ceiling and expected `games`; without a games model every total assumes 17 games), `modelNotes.ts` (placeholder), `modelManifest.ts` (`targetSeason`, `generatedAt`, `exportSchemaVersion`, promote match counts).
4. The Draft Room shows a **Model** chip (`<season> · <generated date>`) from `modelManifest` via `defaultInputs.ts`.
5. Bump `exportSchemaVersion` (`manifest.py`) whenever the `Ranking` / `Projection` shapes change.
6. Never commit `data/raw/`, `data/model/` or vendor CSVs.

---

## Pipeline manifest

`data/model/pipeline_manifest.json` (gitignored) is written at the end of every build. It holds `targetSeason`, `seasons`, `scoring`, `ingestSource`, per-stage results, one record per artifact (present, mtime, size), the `export` block (match counts, Sleeper cache origin) and the `gates` results.

---

## Typed boundaries

- **`schemas.py`**: `StageResult`, `IngestSource`, `ExportMeta`, `GateRecord`, `PipelineManifest` (camelCase on disk, snake_case in Python, unknown keys rejected).
- **`artifact_schemas.py`**: a Pydantic contract per `data/model/*.json` artifact (including the promote match report) plus the committed ingest schema bundle. `io.py` validates on every write (before touching disk) and read. Payloads are never rewritten, so output stays byte-identical.
- **`row_schemas.py`**: strict row models for importer output (`HistoricalPlayerSeason`, `AdvancedPlayerRow`). `ingest/parse.py` validates every parsed row and raises `IngestRowError` with season/position/row context. Non-core statistics columns (kicker/DST) go to the open `stats` dict; advanced rows reject unmapped columns.
- **`sleeper_schemas.py`**: the Sleeper player cache is validated on load and before a refresh is written, so a bad refresh never overwrites a good cache. Only the fields the matcher reads are typed.
- **`config.SeasonModelConfig`**: validated config (known scoring mode, at least one season).
- **`pipeline.BuildRun`**: owns the stage list and shared context for one run; `run_build()` is a thin wrapper.
- The numeric core (`stats`, `scores`, `weights`, `profiles`, `projections`) stays plain functions over dicts so numbers match the old Node pipeline exactly.

---

## Tests

- `tests/synthetic_source.py` generates deterministic CSVs from the real column contract (no vendor data). `tests/test_pipeline_smoke.py` runs `fcc build` against them in a subprocess, with `FCC_DATA_MODEL` redirecting artifacts to a temp dir. CI runs it with the rest of pytest.
- CI (`.github/workflows/model-python.yml`) runs `ruff check`, `ruff format --check` and pytest. Promote's prettier step needs Node, so promote itself is not run in that workflow.
- `fcc fetch` (live FantasyPros API) needs a paid key and is not exercised by tests or CI. The CSV import path is the verified one.

---

## Yearly checklist

1. Download the six FantasyPros statistics CSVs (QB, RB, WR, TE, K, DST) into the source folder (`<source>/<season>/…`). The four advanced-stats CSVs are optional: they only feed the line/QB context profiles and experiments, which the shipped rankings and projections do not use. When they are absent the `profiles` and `correlations` stages are recorded as skipped.
2. `npm run data:build -- --seasons … --season <target> --promote [--refresh-sleeper]`
3. Review the printed gates and `data/model/app_promote_match_report.json`.
4. `npm run lint && npm run test && npm run build`
5. Commit only `src/data/generated/`.

---

## Related docs

- [models/README.md](README.md): layout and setup
- [notebooks/README.md](notebooks/README.md): Jupyter workbooks and the CLI table
- [player-ranking/README.md](player-ranking/README.md): methods and artifact semantics
- [data/model/README.md](../data/model/README.md): the gitignored artifact folder
- [fcc_model/ingest/README.md](fcc_model/ingest/README.md): CSV schema contract (`schema_reports.json`)
