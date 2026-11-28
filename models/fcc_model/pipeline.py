"""Python model path — full artifact chain + promote."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .config import SeasonModelConfig
from .io import (
    load_historical_players,
    load_json_artifact,
    load_production_scores,
    write_json_artifact,
)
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
from .schemas import ExportMeta, IngestSource, PipelineManifest, StageResult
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
    """Requires `historical_player_seasons.json` from `fcc import`.

    Gates also need the upstream artifacts.
    """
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


@dataclass
class BuildOptions:
    """Flags for one `fcc build` run."""

    skip_import: bool = False
    force_import: bool = False
    precheck: bool = False
    promote: bool = False
    refresh_sleeper: bool = False


@dataclass
class BuildRun:
    """One ingest → model → export run; owns the stage list and shared context."""

    config: SeasonModelConfig
    options: BuildOptions = field(default_factory=BuildOptions)
    stages: list[StageResult] = field(default_factory=list)
    ingest_source: IngestSource | None = None
    export: ExportMeta | None = None
    _data: dict[str, Any] | None = field(default=None, repr=False)

    # -- ingest ---------------------------------------------------------------

    def _precheck(self) -> None:
        from .ingest.run import run_check

        code = run_check(
            source_arg=self.config.fantasypros_source, seasons=self.config.seasons
        )
        if code != 0:
            raise PipelineError("`fcc check` failed — fix CSVs before build.")

    def _reuse_ingest(self) -> None:
        try:
            ingest = load_json_artifact("ingest_manifest.json")
        except FileNotFoundError as error:
            raise PipelineError(
                "Missing ingest artifacts — run without --skip-import "
                "or run `fcc import` first."
            ) from error
        raw_source = ingest.get("source")
        self.ingest_source = (
            IngestSource(root=raw_source["root"], origin=raw_source["origin"])
            if raw_source
            else None
        )
        self.stages.append(StageResult(name="import", meta={"skipped": True}))

    def _ingest(self) -> None:
        if self.options.skip_import:
            self._reuse_ingest()
            return
        stage, self.ingest_source = stage_import(
            self.config, force=self.options.force_import
        )
        self.stages.append(stage)

    # -- model ----------------------------------------------------------------

    @property
    def data(self) -> dict[str, Any]:
        if self._data is None:
            self._data = stage_load_context(self.config)
        return self._data

    def _model(self) -> None:
        self.stages.append(stage_profiles(self.config, self.data))
        self.stages.append(stage_scores(self.config))
        self.stages.append(stage_correlations(self.config, self.data))
        self.stages.append(stage_weights(self.config))
        self.stages.append(stage_projections(self.config))

    # -- export ---------------------------------------------------------------

    def _export(self) -> None:
        if not self.options.promote:
            return
        stage, self.export = stage_promote(
            self.config, refresh_sleeper=self.options.refresh_sleeper
        )
        self.stages.append(stage)

    # -- orchestration --------------------------------------------------------

    def manifest(self) -> PipelineManifest:
        return build_pipeline_manifest(
            seasons=self.config.seasons,
            target_season=self.config.target_season,
            scoring=self.config.scoring,
            stages=self.stages,
            promote=self.export,
            ingest_source=self.ingest_source,
        )

    def run(self) -> dict[str, Any]:
        if self.options.precheck:
            self._precheck()
        self._ingest()
        self._model()
        self._export()
        manifest = self.manifest()
        return {
            "stages": self.stages,
            "manifest_path": write_pipeline_manifest(manifest),
            "manifest": manifest,
            "export": self.export,
        }


def run_build(
    config: SeasonModelConfig,
    *,
    scoring: str | None = None,
    skip_import: bool = False,
    force_import: bool = False,
    precheck: bool = False,
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    """Full chain, in order.

    import → profiles → scores → correlations → weights → projections → [promote].
    """
    if scoring is not None and scoring != config.scoring:
        config = config.model_copy(update={"scoring": scoring})
    options = BuildOptions(
        skip_import=skip_import,
        force_import=force_import,
        precheck=precheck,
        promote=promote,
        refresh_sleeper=refresh_sleeper,
    )
    return BuildRun(config, options).run()
