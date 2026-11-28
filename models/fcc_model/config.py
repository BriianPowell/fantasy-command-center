"""Shared CLI/workbook configuration."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .scoring import RULES_BY_SCORING_TYPE

SCORING_MODES = tuple(RULES_BY_SCORING_TYPE)


class SeasonModelConfig(BaseModel):
    """Edit at the top of the workbook each year."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    seasons: list[str] = Field(min_length=1)
    target_season: str
    scoring: str = "standard"
    fantasypros_source: str | None = None
    max_unmatched_promote: int = Field(default=10, ge=0)
    require_projection_trusted: tuple[str, ...] = ("QB", "RB", "WR", "TE")

    @field_validator("scoring")
    @classmethod
    def _known_scoring(cls, value: str) -> str:
        if value not in SCORING_MODES:
            raise ValueError(f"scoring must be one of {', '.join(SCORING_MODES)}")
        return value

    def npm_seasons_flag(self) -> str:
        return ",".join(self.seasons)

    def extra_env(self) -> dict[str, str]:
        env: dict[str, str] = {}
        if self.fantasypros_source:
            env["FANTASYPROS_DATA_DIR"] = self.fantasypros_source
        return env
