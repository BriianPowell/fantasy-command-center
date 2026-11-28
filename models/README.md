# Offline model (`models/`)

FantasyPros CSVs → JSON under `data/model/` → promoted TS in `src/data/generated/`.

**The model plane is Python only** (`fcc` CLI). The web app (Vite/React) stays in `src/`.

| Path                                         | Role                                                                          |
| -------------------------------------------- | ----------------------------------------------------------------------------- |
| [`fcc_model/`](fcc_model/)                   | Python package (`uv run fcc …`)                                               |
| [`fcc_model/tests/`](fcc_model/tests/)       | Pytest (ingest, scores, promote, …)                                           |
| [`fcc_model/ingest/`](fcc_model/ingest/)     | CSV check + import + `schema_reports.json`                                    |
| [`ingest/fantasypros/`](ingest/fantasypros/) | Pointer README (implementation is Python)                                     |
| [`player-ranking/`](player-ranking/)         | Runbook + method notes                                                        |
| [`notebooks/`](notebooks/)                   | Yearly workbook + explorer (Jupyter)                                          |
| [`PIPELINE.md`](PIPELINE.md)                 | How the ingest → model → export pipeline works (`fcc build`, manifest, gates) |

**Setup:** repo-root `pyproject.toml` + `uv sync --group dev` (see [notebooks/README.md](notebooks/README.md)).

**Typical flow (today):** `data:check` → `data:import` → `data:profiles` → `data:scores` → `data:correlations` → `data:weights` → `data:projections` → `data:promote` → `npm run build`.

**Full rebuild:** `npm run data:build` — see [PIPELINE.md](PIPELINE.md).
