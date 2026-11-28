"""Python model path — full artifact chain + promote."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .config import SeasonModelConfig
from .io import load_json_artifact, load_historical_players, load_production_scores, write_json_artifact
from .manifest import build_pipeline_manifest, write_pipeline_manifest
from .pipeline_stages import (
    PipelineError,
    stage_correlations,
    stage_import,
    stage_load_context,
    stage_profiles,
    stage_projections,
    stage_promote,
    stage_scores,
    stage_weights,
)
from .projections import build_point_projections_from_scores
from .promote import promote_to_prod
from .schemas import ExportMeta, IngestSource, StageResult
from .scores import build_scores_from_historical
from .weights import build_production_weights_artifact


def build_projections_artifact(
    scores: pd.DataFrame, seasons: list[str], *, generated_at: str | None = None
) -> dict[str, Any]:
    return build_point_projections_from_scores(
        scores, seasons, generated_at=generated_at
    )


def run_full_pipeline(
    config: SeasonModelConfig,
    *,
    scoring: str = "standard",
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    """Requires `historical_player_seasons.json` from `fcc import` (and upstream artifacts for gates)."""
    players_df, hist_meta = load_historical_players()
    seasons = config.seasons
    generated_at = hist_meta.get("generatedAt")

    scores_blob = build_scores_from_historical(players_df, seasons, scoring=scoring)
    scores_path = write_json_artifact("player_production_scores.json", scores_blob)

    scores_df = pd.DataFrame(scores_blob["scores"])

    weights_blob = build_production_weights_artifact(
        players_df, seasons, generated_at=generated_at
    )
    weights_path = write_json_artifact(
        "production_weight_validation.json", weights_blob
    )

    projections = build_point_projections_from_scores(
        scores_df, seasons, generated_at=scores_blob.get("generatedAt")
    )
    projections_path = write_json_artifact("point_projections.json", projections)

    out: dict[str, Any] = {
        "paths": {
            "scores": scores_path,
            "weights": weights_path,
            "projections": projections_path,
        },
        "scores": scores_blob,
        "weights": weights_blob,
        "projections": projections,
    }

    if promote:
        out["promote"] = promote_to_prod(
            scores_artifact=scores_blob,
            projections_artifact=projections,
            season=config.target_season,
            refresh_sleeper=refresh_sleeper,
        )

    return out


def run_python_model(
    target_season: str,
    seasons: list[str],
    *,
    projections_artifact: dict[str, Any] | None = None,
    write_projections_json: bool = True,
    projections_filename: str = "point_projections.json",
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    scores_df, scores_blob = load_production_scores()
    projections = projections_artifact or build_projections_artifact(
        scores_df, seasons, generated_at=scores_blob.get("generatedAt")
    )

    out: dict[str, Any] = {
        "target_season": target_season,
        "seasons": seasons,
        "projections": projections,
        "scores_meta": scores_blob,
    }

    if write_projections_json:
        out["projections_path"] = write_json_artifact(projections_filename, projections)

    if promote:
        out["promote"] = promote_to_prod(
            scores_artifact=scores_blob,
            projections_artifact=projections,
            season=target_season,
            refresh_sleeper=refresh_sleeper,
        )

    return out


def run_build(
    config: SeasonModelConfig,
    *,
    scoring: str = "standard",
    skip_import: bool = False,
    force_import: bool = False,
    precheck: bool = False,
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    """Full chain: import → profiles → scores → correlations → weights → projections → [promote]."""
    if precheck:
        from .ingest.run import run_check

        code = run_check(source_arg=config.fantasypros_source, seasons=config.seasons)
        if code != 0:
            raise PipelineError("`fcc check` failed — fix CSVs before build.")

    stages: list[StageResult] = []
    ingest_source: IngestSource | None = None

    if skip_import:
        try:
            ingest = load_json_artifact("ingest_manifest.json")
            raw_source = ingest.get("source")
            ingest_source = (
                IngestSource(root=raw_source["root"], origin=raw_source["origin"])
                if raw_source
                else None
            )
        except FileNotFoundError as error:
            raise PipelineError(
                "Missing ingest artifacts — run without --skip-import or run `fcc import` first."
            ) from error
        stages.append(StageResult(name="import", meta={"skipped": True}))
    else:
        import_stage, ingest_source = stage_import(config, force=force_import)
        stages.append(import_stage)

    data = stage_load_context(config)
    stages.append(stage_profiles(config, data))
    stages.append(stage_scores(config))
    stages.append(stage_correlations(config, data))
    stages.append(stage_weights(config))
    stages.append(stage_projections(config))

    export_meta: ExportMeta | None = None
    if promote:
        promote_stage, export_meta = stage_promote(
            config, refresh_sleeper=refresh_sleeper
        )
        stages.append(promote_stage)

    manifest = build_pipeline_manifest(
        seasons=config.seasons,
        target_season=config.target_season,
        scoring=scoring,
        stages=stages,
        promote=export_meta,
        ingest_source=ingest_source,
    )
    manifest_path = write_pipeline_manifest(manifest)

    return {
        "stages": stages,
        "manifest_path": manifest_path,
        "manifest": manifest,
        "export": export_meta,
    }