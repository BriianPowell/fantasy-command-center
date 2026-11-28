# Offline model (`fcc`)

Python **`fcc`** owns the full offline chain: CSV check/import through promote.

**Pipeline architecture (target design):** [../PIPELINE.md](../PIPELINE.md).

## Setup

```sh
# Repo root (matches .envrc / direnv)
uv sync --group dev
```

## Yearly flow

```sh
# 1. CSVs
npm run data:check -- --seasons 2021,2022,2023,2024,2025
npm run data:import -- --seasons 2021,2022,2023,2024,2025

# 2. Profiles + model
npm run data:profiles -- --seasons 2021,2022,2023,2024,2025
npm run data:scores -- --seasons 2021,2022,2023,2024,2025
npm run data:correlations -- --seasons 2021,2022,2023,2024,2025
npm run data:pipeline -- --seasons 2021,2022,2023,2024,2025 --season 2025
# pipeline = scores → weights → projections (run correlations after scores)
# Optional: data:promote -- --season 2025 --refresh-sleeper

# 3. App
npm run lint && npm run test && npm run build
```

CLI equivalent: `uv run fcc <command> …`

## Commands

| npm                 | `fcc`          | Output                                                                  |
| ------------------- | -------------- | ----------------------------------------------------------------------- |
| `data:fetch`        | `fetch`        | optional API snapshots → `data/raw/`                                    |
| `data:check`        | `check`        | (validation only)                                                       |
| `data:import`       | `import`       | `historical_player_seasons.json`, `advanced_player_rows.json`, manifest |
| `data:profiles`     | `profiles`     | `team_oline_profiles.json`, `team_dline_profiles.json`                  |
| `data:scores`       | `scores`       | `player_production_scores.json`                                         |
| `data:correlations` | `correlations` | `correlations.json`                                                     |
| `data:weights`      | `weights`      | `production_weight_validation.json`                                     |
| `data:projections`  | `projections`  | `point_projections.json`                                                |
| `data:promote`      | `promote`      | `src/data/generated/*.ts`                                               |
| `data:pipeline`     | `pipeline`     | scores + weights + projections (`--promote` optional)                   |

## Notebooks

Import `SeasonModelConfig` from **`fcc_model.config`**, gates from **`fcc_model.runbook`**.

| Notebook                      | Purpose                            |
| ----------------------------- | ---------------------------------- |
| `model_player_explorer.ipynb` | Cohort view + promote              |
| `season_model_workbook.ipynb` | Gates, pipeline, calibration plots |

```sh
uv run pytest models/fcc_model/tests/
FCC_SCORES_PARITY=1 uv run pytest models/fcc_model/tests/test_scores_parity.py  # optional local golden
```

## Schema changes

Edit `models/fcc_model/ingest/schema_reports.json` when FantasyPros changes CSV layouts (see `models/fcc_model/ingest/README.md`).
