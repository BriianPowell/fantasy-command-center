"""nflverse game lines -> team-season implied totals (#41).

Source: the `schedules` release of `nflverse/nflverse-data` (`games.csv`, refreshed
daily in season; same columns as the older `nfldata` file; one row per game, with the
closing `spread_line` and `total_line`). It is free and needs no key. The raw file is
cached under `data/raw/nflverse/` and, like every vendor snapshot, is gitignored.
Attribute the nflverse project when presenting anything derived from it, and check
its current license terms before redistributing lines.

An implied team total is the points the market expects that team to score:
`spread_line` is positive when the home team is favoured, so
`home = (total + spread) / 2` and `away = (total - spread) / 2`.

Lines only exist close to kickoff, so there are no true preseason totals here (those
come from season win totals, a paid feed). Two signals are derived per team-season:
the average over the regular season, and the week-1 total.
"""

from __future__ import annotations

import csv
import io
import urllib.request
from datetime import UTC, datetime
from typing import Any

from .paths import DATA_RAW

GAMES_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"
)
CACHE_PATH = DATA_RAW / "nflverse" / "games.csv"

# nflverse team code -> FantasyPros team code (the only two that differ).
TEAM_ALIASES = {"JAX": "JAC", "LA": "LAR"}


def fetch_games_csv() -> str:
    with urllib.request.urlopen(GAMES_URL, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f"nflverse fetch failed: {response.status}")
        return response.read().decode("utf-8")


def load_games(*, refresh: bool = False) -> list[dict[str, str]]:
    if refresh or not CACHE_PATH.is_file():
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(fetch_games_csv(), encoding="utf-8")
    text = CACHE_PATH.read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(text)))


def _team(code: str) -> str:
    return TEAM_ALIASES.get(code, code)


def _number(value: str | None) -> float | None:
    return float(value) if value not in (None, "") else None


def team_games(games: list[dict[str, str]], seasons: list[str]) -> list[dict[str, Any]]:
    """One row per team-game with its implied total (regular season, lines present)."""
    rows: list[dict[str, Any]] = []
    for game in games:
        if game["season"] not in seasons or game["game_type"] != "REG":
            continue
        total, spread = _number(game["total_line"]), _number(game["spread_line"])
        if total is None or spread is None:
            continue
        for team, implied in (
            (game["home_team"], (total + spread) / 2),
            (game["away_team"], (total - spread) / 2),
        ):
            rows.append(
                {
                    "team": _team(team),
                    "season": game["season"],
                    "week": int(game["week"]),
                    "implied": implied,
                }
            )
    return rows


def team_implied_totals(
    games: list[dict[str, str]], seasons: list[str]
) -> list[dict[str, Any]]:
    by_team: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in team_games(games, seasons):
        by_team.setdefault((row["team"], row["season"]), []).append(row)

    records = []
    for (team, season), rows in sorted(by_team.items()):
        rows.sort(key=lambda row: row["week"])
        records.append(
            {
                "team": team,
                "season": season,
                "games": len(rows),
                "avgImpliedTotal": round(
                    sum(row["implied"] for row in rows) / len(rows), 2
                ),
                "week1ImpliedTotal": round(rows[0]["implied"], 2),
            }
        )
    return records


def build_implied_totals_artifact(
    games: list[dict[str, str]], seasons: list[str]
) -> dict[str, Any]:
    return {
        "generatedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": "nflverse/nflverse-data schedules games.csv",
        "sourceUrl": GAMES_URL,
        "seasons": seasons,
        "records": team_implied_totals(games, seasons),
    }
