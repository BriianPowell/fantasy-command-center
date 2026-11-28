# FantasyPros ingestion (Python)

The offline ingest implementation lives in **`models/fcc_model/ingest/`**.

- Column contract: `models/fcc_model/ingest/schema_reports.json` (edit in place; add `versions` entries when FantasyPros changes headers).
- CLI: `uv run fcc check` / `uv run fcc import` (npm `data:check` / `data:import`).
- Tests: `uv run pytest models/fcc_model/tests/test_ingest_*.py`

See `models/fcc_model/ingest/README.md` and `models/player-ranking/README.md` for the yearly runbook.
