"""Shared CLI/workbook configuration."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SeasonModelConfig:
    """Edit at the top of the workbook each year."""

    seasons: list[str]
    target_season: str
    scoring: str = "standard"
    fantasypros_source: str | None = None
    max_unmatched_promote: int = 10
    require_projection_trusted: tuple[str, ...] = ("QB", "RB", "WR", "TE")

    def npm_seasons_flag(self) -> str:
        return ",".join(self.seasons)

    def extra_env(self) -> dict[str, str]:
        env: dict[str, str] = {}
        if self.fantasypros_source:
            env["FANTASYPROS_DATA_DIR"] = self.fantasypros_source
        return env