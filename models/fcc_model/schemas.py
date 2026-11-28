"""Typed shapes for pipeline lineage (stages, export meta, manifest).

JSON keys stay camelCase so `pipeline_manifest.json` is unchanged; Python
attributes are snake_case. Dump with `to_json_dict()`.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base: snake_case in Python, camelCase on disk."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


class StageResult(CamelModel):
    name: str
    paths: dict[str, str] = Field(default_factory=dict)
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def skipped(self) -> bool:
        return bool(self.meta.get("skipped"))


class IngestSource(CamelModel):
    root: str
    origin: str


class ExportMeta(CamelModel):
    target_season: str
    matched: int
    ambiguous: int
    unmatched: int
    sleeper_origin: str | None = None
    generated_ts_paths: dict[str, str] = Field(default_factory=dict)


class ArtifactRecord(CamelModel):
    name: str
    present: bool
    mtime_utc: str | None = None
    size_kb: float | None = None


class GateRecord(CamelModel):
    name: str
    passed: bool
    detail: str


class PipelineManifest(CamelModel):
    generated_at: str
    export_schema_version: int
    seasons: list[str]
    target_season: str
    scoring: str
    ingest_source: IngestSource | None = None
    stages: list[StageResult]
    artifacts: list[ArtifactRecord]
    export: ExportMeta | None = None
    gates: list[GateRecord] = Field(default_factory=list)
