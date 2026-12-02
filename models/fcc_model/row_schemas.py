"""Typed rows produced by the FantasyPros importer.

Every column the importer can emit is declared, so an unexpected key (a new
vendor column mapped without updating the model) fails loudly at import time
instead of silently flowing into the artifacts. Validation never rewrites rows.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .schemas import CamelModel

Position = Literal["QB", "RB", "WR", "TE", "K", "DEF"]
SEASON_PATTERN = r"^\d{4}$"


class IngestRowError(ValueError):
    """A parsed CSV row does not match its row contract."""


class SourceStamp(CamelModel):
    source: str
    imported_at: str
    version: str


class HistoricalPlayerSeason(CamelModel):
    """One player-season from a FantasyPros statistics report."""

    player_name: str = Field(min_length=1)
    # Stable vendor id; only the nflverse source supplies it (FantasyPros has none).
    player_id: str | None = None
    team: str | None = None
    position: Position
    season: str = Field(pattern=SEASON_PATTERN)
    games: float = Field(ge=0)
    fantasy_points: float
    fantasy_points_per_game: float
    source: SourceStamp

    # Core stat columns shared by several positions (absent when not reported).
    carries: float | None = None
    fumbles_lost: float | None = None
    interceptions_thrown: float | None = None
    passing_touchdowns: float | None = None
    passing_yards: float | None = None
    receiving_targets: float | None = None
    receiving_touchdowns: float | None = None
    receiving_yards: float | None = None
    receptions: float | None = None
    rushing_touchdowns: float | None = None
    rushing_yards: float | None = None
    target_share: float | None = None

    # Position-specific extras (kicker and DST columns).
    stats: dict[str, float] | None = None


class AdvancedPlayerRow(CamelModel):
    """One player-season from a FantasyPros advanced report."""

    player_name: str = Field(min_length=1)
    team: str | None = None
    position: Position
    season: str = Field(pattern=SEASON_PATTERN)

    games: float | None = Field(default=None, ge=0)
    pass_attempts: float | None = None
    passing_yards: float | None = None
    pocket_time: float | None = None
    sacks_taken: float | None = None
    knockdowns: float | None = None
    hurries: float | None = None
    blitzes: float | None = None
    rush_attempts: float | None = None
    rushing_yards: float | None = None
    yards_before_contact: float | None = None
    yards_before_contact_per_attempt: float | None = None
    yards_after_contact: float | None = None
    yards_after_contact_per_attempt: float | None = None
    receptions: float | None = None
    receiving_yards: float | None = None
    targets: float | None = None
    target_share: float | None = None

    # Opportunity and efficiency columns (issue #39).
    air_yards: float | None = None
    yards_after_catch: float | None = None
    broken_tackles: float | None = None
    catchable_targets: float | None = None
    drops: float | None = None
    red_zone_targets: float | None = None
    deep_passes20: float | None = None
    poor_throws: float | None = None
    red_zone_attempts: float | None = None
