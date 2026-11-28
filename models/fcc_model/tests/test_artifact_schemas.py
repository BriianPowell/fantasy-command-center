import json

import pytest

from fcc_model import io as fcc_io
from fcc_model.artifact_schemas import ArtifactValidationError, validate_artifact

SOURCE = {
    "source": "fantasypros",
    "importedAt": "2026-01-01T00:00:00Z",
    "version": "v1",
}


def _scores(**row_overrides):
    row = {
        "playerName": "A B",
        "team": "XYZ",
        "position": "QB",
        "season": "2025",
        "games": 17.0,
        "fantasyPoints": 300.0,
        "fantasyPointsPerGame": 17.6,
        "productionScore": 88.1,
        "positionRank": 1,
        "qualified": True,
        "components": {"fantasyPointsPerGame": 90.0},
    }
    row.update(row_overrides)
    return {
        "generatedAt": "t",
        "seasons": ["2025"],
        "scoring": "standard (default)",
        "weights": {"QB": {"minGames": 8, "metrics": {"fantasyPointsPerGame": 0.4}}},
        "scoredCount": 1,
        "unscoredCount": 0,
        "scores": [row],
    }


def test_valid_scores_artifact_passes():
    model = validate_artifact("player_production_scores.json", _scores())
    assert model is not None
    assert len(model.qualified_scores()) == 1


def test_wrong_type_is_reported_with_field_path():
    with pytest.raises(ArtifactValidationError, match=r"positionRank|position_rank"):
        validate_artifact(
            "player_production_scores.json", _scores(positionRank="first")
        )


def test_unknown_key_is_rejected():
    with pytest.raises(ArtifactValidationError):
        validate_artifact("player_production_scores.json", _scores(surprise=1))


def test_unregistered_artifact_is_not_validated():
    assert validate_artifact("app_promote_match_report.json", {"anything": 1}) is None


def _historical_payload(**record_overrides):
    record = {
        "playerName": "A B",
        "team": "XYZ",
        "position": "QB",
        "season": "2025",
        "games": 17.0,
        "fantasyPoints": 300.0,
        "fantasyPointsPerGame": 17.6,
        "passingYards": 4000.0,
        "source": SOURCE,
    }
    record.update(record_overrides)
    return {
        "generatedAt": "t",
        "seasons": ["2025"],
        "recordCount": 1,
        "records": [record],
    }


def test_historical_records_accept_core_stats_and_position_extras():
    payload = _historical_payload(stats={"sacks": 40.0})
    assert validate_artifact("historical_player_seasons.json", payload) is not None


def test_historical_records_reject_unmapped_columns():
    with pytest.raises(ArtifactValidationError):
        validate_artifact(
            "historical_player_seasons.json", _historical_payload(mysteryColumn=1.0)
        )


def test_historical_records_require_core_fields():
    payload = _historical_payload()
    del payload["records"][0]["fantasyPoints"]
    with pytest.raises(ArtifactValidationError):
        validate_artifact("historical_player_seasons.json", payload)


def test_write_validates_before_touching_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(fcc_io, "DATA_MODEL", tmp_path)
    with pytest.raises(ArtifactValidationError):
        fcc_io.write_json_artifact("player_production_scores.json", {"scores": []})
    assert not (tmp_path / "player_production_scores.json").exists()

    fcc_io.write_json_artifact("player_production_scores.json", _scores())
    written = json.loads((tmp_path / "player_production_scores.json").read_text())
    assert written == _scores()  # payload lands unchanged
