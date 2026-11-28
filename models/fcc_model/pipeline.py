"""Python model path — full artifact chain + promote."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import SeasonModelConfig
from .io import load_json_artifact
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
from .runbook import GateResult, evaluate_build_gates
from .schemas import (
    ExportMeta,
    GateRecord,
    IngestSource,
    PipelineManifest,
    StageResult,
)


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
    gates: list[GateResult] = field(default_factory=list)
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

    # -- gates ----------------------------------------------------------------

    def _gate(self) -> None:
        self.gates = evaluate_build_gates(self.config, promoted=self.options.promote)

    # -- orchestration --------------------------------------------------------

    def manifest(self) -> PipelineManifest:
        return build_pipeline_manifest(
            seasons=self.config.seasons,
            target_season=self.config.target_season,
            scoring=self.config.scoring,
            stages=self.stages,
            promote=self.export,
            ingest_source=self.ingest_source,
            gates=[
                GateRecord(name=g.name, passed=g.passed, detail=g.detail)
                for g in self.gates
            ],
        )

    def run(self) -> dict[str, Any]:
        if self.options.precheck:
            self._precheck()
        self._ingest()
        self._model()
        self._export()
        self._gate()
        manifest = self.manifest()
        return {
            "stages": self.stages,
            "manifest_path": write_pipeline_manifest(manifest),
            "manifest": manifest,
            "export": self.export,
            "gates": self.gates,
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
