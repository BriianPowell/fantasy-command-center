"""Expected pipeline artifacts and freshness checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .paths import DATA_MODEL

# Minimum set before promote (see PIPELINE.md).
PIPELINE_ARTIFACTS: tuple[str, ...] = (
    "historical_player_seasons.json",
    "ingest_manifest.json",
    "player_production_scores.json",
    "production_weight_validation.json",
    "point_projections.json",
)

# Built only when the optional advanced reports are imported (context experiments;
# the shipped rankings and projections do not read them).
ADVANCED_ARTIFACTS: tuple[str, ...] = (
    "advanced_player_rows.json",
    "team_oline_profiles.json",
    "team_dline_profiles.json",
    "correlations.json",
)

OPTIONAL_ARTIFACTS: tuple[str, ...] = (
    *ADVANCED_ARTIFACTS,
    "app_promote_match_report.json",
    "pipeline_manifest.json",
)


@dataclass(frozen=True)
class ArtifactStatus:
    name: str
    present: bool
    mtime_utc: str | None
    size_kb: float | None


def artifact_status(name: str) -> ArtifactStatus:
    path = DATA_MODEL / name
    if not path.is_file():
        return ArtifactStatus(name, False, None, None)
    stat = path.stat()
    mtime = datetime.fromtimestamp(stat.st_mtime, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    return ArtifactStatus(name, True, mtime, round(stat.st_size / 1024, 1))


def pipeline_inventory(
    *,
    include_optional: bool = True,
) -> list[ArtifactStatus]:
    names = list(PIPELINE_ARTIFACTS)
    if include_optional:
        names.extend(OPTIONAL_ARTIFACTS)
    return [artifact_status(name) for name in names]


def seasons_aligned(
    config_seasons: list[str],
    target_season: str,
    scores_meta: dict[str, Any],
    projections: dict[str, Any],
) -> list[tuple[str, bool, str]]:
    """Human-readable alignment checks between CONFIG and artifacts."""
    checks: list[tuple[str, bool, str]] = []
    score_seasons = list(scores_meta.get("seasons") or [])
    proj_seasons = list(projections.get("seasons") or [])

    checks.append(
        (
            "target_in_score_seasons",
            target_season in score_seasons,
            f"target={target_season} score_seasons={score_seasons}",
        )
    )
    checks.append(
        (
            "config_seasons_match_projections",
            config_seasons == proj_seasons,
            f"config={config_seasons} projections={proj_seasons}",
        )
    )
    checks.append(
        (
            "config_seasons_match_scores",
            config_seasons == score_seasons,
            f"config={config_seasons} scores={score_seasons}",
        )
    )
    return checks
