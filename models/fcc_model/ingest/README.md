# FantasyPros CSV ingest (Python)

The six `statistics-*` reports are required; the four `advanced-*` reports are
optional (the shipped model does not read them).

`fcc check` validates exports before import; `fcc import` writes
`historical_player_seasons.json`, `advanced_player_rows.json`, and `ingest_manifest.json`.

## Schema changes

When FantasyPros changes a CSV layout:

1. Run `npm run data:check` — it names the first bad column.
2. Edit `schema_reports.json`: add a new `{ "version": "v2", "header", "columns" }` entry on that report (keep older versions for prior seasons).
3. `uv run pytest models/fcc_model/tests/test_ingest_schema.py`

```sh
fcc check
fcc import --seasons 2024,2025
```
