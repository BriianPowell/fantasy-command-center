from fcc_model.manifest import EXPORT_SCHEMA_VERSION, build_pipeline_manifest


def test_build_pipeline_manifest_shape():
    manifest = build_pipeline_manifest(
        seasons=["2024", "2025"],
        target_season="2025",
        scoring="standard",
        stages=[{"name": "scores", "paths": {}, "meta": {}}],
        promote={"matched": 10, "unmatched": 0},
        ingest_source={"root": "/tmp", "origin": "env"},
    )
    assert manifest["targetSeason"] == "2025"
    assert manifest["exportSchemaVersion"] == EXPORT_SCHEMA_VERSION
    assert manifest["export"]["matched"] == 10
    assert any(a["name"] == "historical_player_seasons.json" for a in manifest["artifacts"])