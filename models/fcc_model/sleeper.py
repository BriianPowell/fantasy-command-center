"""Sleeper player cache + FantasyPros name matching."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .names import name_match_keys, vendor_name_lookup_keys
from .paths import DATA_RAW, REPO_ROOT
from .sleeper_schemas import validate_sleeper_cache

SLEEPER_PLAYERS_URL = "https://api.sleeper.app/v1/players/nfl"
CACHE_PATH = DATA_RAW / "sleeper" / "players-nfl.json"

POSITION_ALIASES: dict[str, list[str]] = {
    "DEF": ["DEF", "DST"],
    "DST": ["DEF", "DST"],
}


def sleeper_positions_for(model_position: str) -> list[str]:
    return POSITION_ALIASES.get(model_position, [model_position])


def display_name(player: dict[str, Any]) -> str:
    if player.get("full_name"):
        return str(player["full_name"]).strip()
    return " ".join(
        part for part in (player.get("first_name"), player.get("last_name")) if part
    ).strip()


def index_sleeper_players(
    players_by_id: dict[str, Any], *, include_inactive: bool = False
) -> dict[str, list[dict[str, Any]]]:
    by_name: dict[str, list[dict[str, Any]]] = {}
    for player in players_by_id.values():
        if not player or not player.get("player_id"):
            continue
        if not include_inactive and player.get("active") is False:
            continue
        name = display_name(player)
        if not name:
            continue
        for key in name_match_keys(name):
            bucket = by_name.setdefault(key, [])
            if not any(entry["player_id"] == player["player_id"] for entry in bucket):
                bucket.append(player)
    return by_name


def load_cached_sleeper_players() -> dict[str, Any] | None:
    if not CACHE_PATH.is_file():
        return None
    payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    validate_sleeper_cache(payload)
    return payload


def fetch_sleeper_players() -> dict[str, Any]:
    import urllib.request

    with urllib.request.urlopen(SLEEPER_PLAYERS_URL, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f"Sleeper fetch failed: {response.status}")
        return json.loads(response.read().decode("utf-8"))


def resolve_sleeper_players(*, refresh: bool = False) -> dict[str, Any]:
    if not refresh:
        cached = load_cached_sleeper_players()
        if cached and cached.get("players"):
            return {
                "players": cached["players"],
                "origin": "cache",
                "cached_at": cached.get("cachedAt"),
            }

    players = fetch_sleeper_players()
    cached_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    payload = {"cachedAt": cached_at, "players": players}
    validate_sleeper_cache(payload)
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    return {"players": players, "origin": "network", "cached_at": cached_at}


def _name_pool(
    player_name: str, index: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key in vendor_name_lookup_keys(player_name):
        for player in index.get(key, []):
            pid = player["player_id"]
            if pid in seen:
                continue
            seen.add(pid)
            pool.append(player)
    return pool


def _position_candidates(
    pool: list[dict[str, Any]], position: str
) -> list[dict[str, Any]]:
    accepted = set(sleeper_positions_for(position))
    candidates = []
    for player in pool:
        positions = [player.get("position"), *(player.get("fantasy_positions") or [])]
        if any(code in accepted for code in positions if code):
            candidates.append(player)
    return candidates


def match_sleeper_player(
    player_name: str,
    position: str,
    team: str | None,
    index: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    candidates = _position_candidates(_name_pool(player_name, index), position)

    if not candidates:
        return {"status": "unmatched", "player_id": None, "candidates": []}

    if team:
        team_upper = team.upper()
        team_matches = [
            p for p in candidates if (p.get("team") or "").upper() == team_upper
        ]
        if len(team_matches) == 1:
            return {
                "status": "matched",
                "player_id": team_matches[0]["player_id"],
                "candidates": [p["player_id"] for p in team_matches],
            }
        if len(team_matches) > 1:
            candidates = team_matches

    if len(candidates) == 1:
        return {
            "status": "matched",
            "player_id": candidates[0]["player_id"],
            "candidates": [candidates[0]["player_id"]],
        }

    candidates.sort(key=lambda p: p.get("search_rank") or 9999)
    return {
        "status": "ambiguous",
        "player_id": candidates[0]["player_id"],
        "candidates": [p["player_id"] for p in candidates],
    }


def require_sleeper_cache() -> Path:
    if not CACHE_PATH.is_file():
        raise FileNotFoundError(
            f"Missing {CACHE_PATH.relative_to(REPO_ROOT)} — run "
            "`npm run data:promote` once with network, or call "
            "`resolve_sleeper_players(refresh=True)` from a notebook."
        )
    return CACHE_PATH
