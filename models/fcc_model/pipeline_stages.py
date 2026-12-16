"""Ordered build stages: ingest → model → export."""

from __future__ import annotations

from typing import Any

from fcc_model.config import SeasonModelConfig
from fcc_model.correlations import MIN_OBSERVATIONS, build_correlations
from fcc_model.ingest.load import NoSeasonsError, load_season_data
from fcc_model.ingest.pipeline_data import load_model_season_data
from fcc_model.ingest.run import write_import_artifacts
from fcc_model.ingest.source import SourceResolutionError
from fcc_model.io import (
    load_historical_players,
    load_json_artifact,
    load_optional_json_artifact,
    load_production_scores,
    write_json_artifact,
)
from fcc_model.profiles import build_team_profile_artifacts
from fcc_model.projections import build_point_projections_from_scores
from fcc_model.promote import promote_to_prod
from fcc_model.schemas import ExportMeta, IngestSource, StageResult
from fcc_model.scores import build_scores_from_historical
from fcc_model.weights import build_production_weights_artifact


class PipelineError(Exception):
    """Non-zero build; carries a user-facing message."""


def _stage(name: str, paths: dict[str, str], **meta: Any) -> StageResult:
    return StageResult(name=name, paths=paths, meta=meta)


def stage_import(
    config: SeasonModelConfig, *, force: bool
) -> tuple[StageResult, IngestSource]:
    try:
        data = load_season_data(
            source_arg=config.fantasypros_source, seasons=config.seasons
        )
    except SourceResolutionError as error:
        raise PipelineError(str(error)) from error
    except NoSeasonsError as error:
        raise PipelineError(str(error)) from error

    if data["errorCount"] > 0 and not force:
        raise PipelineError(
            f"{data['errorCount']} validation error(s). Fix CSVs, run `fcc check`, "
            "or pass --force-import."
        )

    paths = write_import_artifacts(data)
    stage = _stage(
        "import",
        paths,
        recordCount=len(data["players"]),
        advancedCount=len(data["advanced"]),
        seasons=data["seasons"],
    )
    source = IngestSource(root=data["root"], origin=data["origin"])
    return stage, source


def stage_load_context(config: SeasonModelConfig) -> dict[str, Any]:
    return load_model_season_data(
        source_arg=config.fantasypros_source, seasons=config.seasons
    )


def _skipped(name: str) -> StageResult:
    return StageResult(
        name=name,
        meta={"skipped": True, "reason": "no advanced reports imported"},
    )


def stage_profiles(config: SeasonModelConfig, data: dict[str, Any]) -> StageResult:
    del config  # seasons already enforced via data
    if not data["advanced"]:
        return _skipped("profiles")
    if data["errorCount"] > 0:
        raise PipelineError(
            f"{data['errorCount']} validation error(s) in season data — "
            "cannot build profiles."
        )
    oline_blob, dline_blob = build_team_profile_artifacts(
        seasons=data["seasons"],
        players=data["players"],
        advanced=data["advanced"],
        imported_at=data["importedAt"],
    )
    paths = {
        "team_oline_profiles.json": write_json_artifact(
            "team_oline_profiles.json", oline_blob
        ),
        "team_dline_profiles.json": write_json_artifact(
            "team_dline_profiles.json", dline_blob
        ),
    }
    return _stage(
        "profiles",
        paths,
        olineCount=len(oline_blob["profiles"]),
        dlineCount=len(dline_blob["profiles"]),
    )


def stage_scores(config: SeasonModelConfig) -> StageResult:
    players_df, _ = load_historical_players()
    blob = build_scores_from_historical(
        players_df, config.seasons, scoring=config.scoring
    )
    path = write_json_artifact("player_production_scores.json", blob)
    return _stage(
        "scores",
        {"player_production_scores.json": path},
        scoredCount=blob["scoredCount"],
    )


def stage_correlations(config: SeasonModelConfig, data: dict[str, Any]) -> StageResult:
    del config
    if not data["advanced"]:
        return _skipped("correlations")
    scores_artifact = load_json_artifact("player_production_scores.json")
    missing = [
        s for s in data["seasons"] if s not in (scores_artifact.get("seasons") or [])
    ]
    if missing:
        raise PipelineError(
            f"player_production_scores.json missing seasons: {', '.join(missing)}"
        )
    scores = [
        row
        for row in scores_artifact.get("scores") or []
        if row.get("season") in data["seasons"]
    ]
    result = build_correlations(
        seasons=data["seasons"],
        advanced=data["advanced"],
        imported_at=data["importedAt"],
        scores=scores,
    )
    blob = {
        "generatedAt": data["importedAt"],
        "seasons": data["seasons"],
        "minObservations": MIN_OBSERVATIONS,
        **result,
    }
    path = write_json_artifact("correlations.json", blob)
    return _stage("correlations", {"correlations.json": path})


def stage_weights(config: SeasonModelConfig) -> StageResult:
    players_df, hist = load_historical_players()
    blob = build_production_weights_artifact(
        players_df, config.seasons, generated_at=hist.get("generatedAt")
    )
    path = write_json_artifact("production_weight_validation.json", blob)
    return _stage("weights", {"production_weight_validation.json": path})


def stage_projections(config: SeasonModelConfig) -> StageResult:
    scores_df, meta = load_production_scores()
    games_model = load_optional_json_artifact("games_model.json")
    blob = build_point_projections_from_scores(
        scores_df,
        config.seasons,
        generated_at=meta.get("generatedAt"),
        games_model=games_model,
    )
    path = write_json_artifact("point_projections.json", blob)
    return _stage(
        "projections",
        {"point_projections.json": path},
        gamesModel=games_model is not None,
    )


def stage_promote(
    config: SeasonModelConfig, *, refresh_sleeper: bool
) -> tuple[StageResult, ExportMeta]:
    _, scores_blob = load_production_scores()
    projections = load_json_artifact("point_projections.json")
    result = promote_to_prod(
        scores_artifact=scores_blob,
        projections_artifact=projections,
        season=config.target_season,
        refresh_sleeper=refresh_sleeper,
    )
    stage = _stage(
        "promote",
        {k: str(v) for k, v in result["paths"].items()},
        matched=result["matched"],
        ambiguous=result["ambiguous"],
        unmatched=result["unmatched"],
        rankings=len(result["rankings"]),
    )
    export_meta = ExportMeta(
        target_season=config.target_season,
        matched=result["matched"],
        ambiguous=result["ambiguous"],
        unmatched=result["unmatched"],
        sleeper_origin=result["sleeper_origin"],
        generated_ts_paths={k: str(v) for k, v in result["paths"].items()},
    )
    return stage, export_meta
