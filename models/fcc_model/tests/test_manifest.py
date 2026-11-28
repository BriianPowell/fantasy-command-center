import pytest
from pydantic import ValidationError

from fcc_model.config import SeasonModelConfig
from fcc_model.manifest import EXPORT_SCHEMA_VERSION, build_pipeline_manifest
from fcc_model.schemas import ExportMeta, IngestSource, PipelineManifest, StageResult


def _manifest():
    return build_pipeline_manifest(
        seasons=["2024", "2025"],
        target_season="2025",
        scoring="standard",
        stages=[StageResult(name="scores")],
        promote=ExportMeta(target_season="2025", matched=10, ambiguous=0, unmatched=0),
        ingest_source=IngestSource(root="/tmp", origin="env"),
    )


def test_build_pipeline_manifest_shape():
    manifest = _manifest()
    assert manifest.target_season == "2025"
    assert manifest.export_schema_version == EXPORT_SCHEMA_VERSION
    assert manifest.export is not None
    assert manifest.export.matched == 10
    assert any(a.name == "historical_player_seasons.json" for a in manifest.artifacts)


def test_manifest_json_keys_are_camel_case_and_round_trip():
    payload = _manifest().to_json_dict()
    assert list(payload)[:3] == ["generatedAt", "exportSchemaVersion", "seasons"]
    assert payload["export"]["targetSeason"] == "2025"
    assert PipelineManifest.model_validate(payload).to_json_dict() == payload


def test_config_rejects_unknown_scoring_and_empty_seasons():
    with pytest.raises(ValidationError):
        SeasonModelConfig(seasons=["2025"], target_season="2025", scoring="bogus")
    with pytest.raises(ValidationError):
        SeasonModelConfig(seasons=[], target_season="2025")
