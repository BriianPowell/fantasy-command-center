"""Pipeline lineage manifest (`data/model/pipeline_manifest.json`)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .artifacts import PIPELINE_ARTIFACTS, artifact_status
from .io import write_json_artifact

EXPORT_SCHEMA_VERSION = 1


def _artifact_records(extra: set[str] | None = None) -> list[dict[str, Any]]:
    names = list(PIPELINE_ARTIFACTS)
    if extra:
        names.extend(sorted(extra))
    records: list[dict[str, Any]] = []
    for name in names:
        status = artifact_status(name)
        records.append(
            {
                "name": name,
                "present": status.present,
                "mtimeUtc": status.mtime_utc,
                "sizeKb": status.size_kb,
            }
        )
    return records


def build_pipeline_manifest(
    *,
    seasons: list[str],
    target_season: str,
    scoring: str,
    stages: list[dict[str, Any]],
    promote: dict[str, Any] | None = None,
    ingest_source: dict[str, str] | None = None,
) -> dict[str, Any]:
    generated_at = datetime.now(timezone.utc).isoformat()
    return {
        "generatedAt": generated_at,
        "exportSchemaVersion": EXPORT_SCHEMA_VERSION,
        "seasons": seasons,
        "targetSeason": target_season,
        "scoring": scoring,
        "ingestSource": ingest_source,
        "stages": stages,
        "artifacts": _artifact_records(
            {"pipeline_manifest.json", "app_promote_match_report.json"}
            if promote
            else None
        ),
        "export": promote,
    }


def write_pipeline_manifest(payload: dict[str, Any]) -> str:
    return write_json_artifact("pipeline_manifest.json", payload)
