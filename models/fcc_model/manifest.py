"""Pipeline lineage manifest (`data/model/pipeline_manifest.json`)."""

from __future__ import annotations

from datetime import UTC, datetime

from .artifacts import PIPELINE_ARTIFACTS, artifact_status
from .io import write_json_artifact
from .schemas import (
    ArtifactRecord,
    ExportMeta,
    GateRecord,
    IngestSource,
    PipelineManifest,
    StageResult,
)

EXPORT_SCHEMA_VERSION = 1


def _artifact_records(extra: set[str] | None = None) -> list[ArtifactRecord]:
    names = list(PIPELINE_ARTIFACTS)
    if extra:
        names.extend(sorted(extra))
    records: list[ArtifactRecord] = []
    for name in names:
        status = artifact_status(name)
        records.append(
            ArtifactRecord(
                name=name,
                present=status.present,
                mtime_utc=status.mtime_utc,
                size_kb=status.size_kb,
            )
        )
    return records


def build_pipeline_manifest(
    *,
    seasons: list[str],
    target_season: str,
    scoring: str,
    stages: list[StageResult],
    promote: ExportMeta | None = None,
    ingest_source: IngestSource | None = None,
    gates: list[GateRecord] | None = None,
) -> PipelineManifest:
    return PipelineManifest(
        generated_at=datetime.now(UTC).isoformat(),
        export_schema_version=EXPORT_SCHEMA_VERSION,
        seasons=seasons,
        target_season=target_season,
        scoring=scoring,
        ingest_source=ingest_source,
        stages=stages,
        artifacts=_artifact_records(
            {"pipeline_manifest.json", "app_promote_match_report.json"}
            if promote
            else None
        ),
        export=promote,
        gates=gates or [],
    )


def write_pipeline_manifest(manifest: PipelineManifest) -> str:
    return write_json_artifact("pipeline_manifest.json", manifest.to_json_dict())
