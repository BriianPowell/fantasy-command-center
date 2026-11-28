"""Contract for the Sleeper player cache (`data/raw/sleeper/players-nfl.json`).

Sleeper's payload is external and loosely typed (for example `search_rank` is an
int for most players and a string for a few), so only the fields the matcher
reads are typed, everything else is tolerated, and nothing is rewritten.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SleeperPlayer(BaseModel):
    model_config = ConfigDict(extra="allow")

    player_id: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    position: str | None = None
    team: str | None = None
    active: bool | None = None
    fantasy_positions: list[str] | None = None
    search_rank: int | str | None = None


class SleeperPlayerCache(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    cached_at: str = Field(alias="cachedAt")
    players: dict[str, SleeperPlayer]


class SleeperCacheError(ValueError):
    """The Sleeper player cache does not match its contract."""


def validate_sleeper_cache(payload: Any) -> SleeperPlayerCache:
    try:
        return SleeperPlayerCache.model_validate(payload)
    except Exception as error:  # pydantic.ValidationError
        raise SleeperCacheError(
            "Sleeper player cache failed schema validation "
            f"(re-run with --refresh-sleeper):\n{error}"
        ) from error
