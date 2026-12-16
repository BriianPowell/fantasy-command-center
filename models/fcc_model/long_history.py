"""Long player history from nflverse season stats (free, keyless, keyed by player id).

The shipped model sees five FantasyPros seasons, which is too little to test age or a
second season of history (see the age and history experiments). nflverse publishes
season stats back to 1999 and a player table with birth date, draft year and rookie
season. This module turns them into the same season table the experiments already
use, so those experiments can be re-run on far more transitions.

Differences from the FantasyPros table, on purpose:

- Players are keyed by nflverse `player_id` (not name), so two players with one name
  never merge. The id is carried in `playerName` as `"Name|id"` because the
  experiment helpers key on that column.
- `fppg` is points per game in the FantasyPros standard scoring (nflverse
  `fantasy_points` plus one point back per interception; see `standard_points`).
- `productionScore` is set to `fppg`: the rank-scaled score is a FantasyPros-pipeline
  artifact, and the shipped fit already prefers raw points per game.
- Regular season only, and a player qualifies at the same 6 games as the pipeline.
"""

from __future__ import annotations

import io
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .paths import DATA_RAW

STATS_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_player/stats_player_reg_{season}.csv"
)
PLAYERS_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"
)
CACHE_DIR = DATA_RAW / "nflverse"
PLAYERS_CACHE = CACHE_DIR / "players.csv"
POSITIONS = ("QB", "RB", "WR", "TE")
MIN_GAMES = 6
FIRST_SEASON = 2006
LAST_SEASON = 2025  # last complete regular season on file
# nflverse `fantasy_points` charges 2 per interception; the FantasyPros numbers the
# shipped model uses charge 1 (fitted: -0.96 per INT, 4.0 per passing TD, -2.0 per
# lost fumble, no other differences), so one point per interception is added back.
INTERCEPTION_ADJUSTMENT = 1.0
TD_POINTS = {"passing_tds": 4.0, "rushing_tds": 6.0, "receiving_tds": 6.0}


def _download(url: str) -> str:
    with urllib.request.urlopen(url, timeout=120) as response:
        if response.status != 200:
            raise RuntimeError(f"nflverse fetch failed: {response.status} {url}")
        return response.read().decode("utf-8")


def _cached(path: Path, url: str, *, refresh: bool) -> str:
    if refresh or not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_download(url), encoding="utf-8")
    return path.read_text(encoding="utf-8")


def load_stats_csv(season: int, *, refresh: bool = False) -> pd.DataFrame:
    path = CACHE_DIR / f"stats_player_reg_{season}.csv"
    text = _cached(path, STATS_URL.format(season=season), refresh=refresh)
    return pd.read_csv(io.StringIO(text))


def load_players_csv(*, refresh: bool = False) -> pd.DataFrame:
    text = _cached(PLAYERS_CACHE, PLAYERS_URL, refresh=refresh)
    return pd.read_csv(io.StringIO(text), low_memory=False)


def standard_points(frame: pd.DataFrame) -> pd.Series:
    """Season points in the FantasyPros standard scoring the shipped model uses."""
    interceptions = frame["passing_interceptions"].fillna(0)
    return (
        frame["fantasy_points"].astype(float) + interceptions * INTERCEPTION_ADJUSTMENT
    )


def season_rows(stats: pd.DataFrame) -> pd.DataFrame:
    """One tidy row per skill-position player-season from a raw stats file."""
    frame = stats[stats["position"].isin(POSITIONS)].copy()
    games = frame["games"].astype(float)
    td_points = sum(frame[col].fillna(0) * pts for col, pts in TD_POINTS.items())
    carries = frame["carries"].fillna(0)
    targets = frame["targets"].fillna(0)
    out = pd.DataFrame(
        {
            "playerId": frame["player_id"],
            "name": frame["player_display_name"],
            "position": frame["position"],
            "team": frame["recent_team"],
            "season": frame["season"].astype(str),
            "games": games,
            "fppg": standard_points(frame) / games,
            "td_ppg": td_points / games,
        }
    )
    opportunity = pd.Series(np.nan, index=frame.index)
    for position, per_season in (
        ("QB", carries),
        ("RB", carries + targets),
        ("WR", targets),
        ("TE", targets),
    ):
        mask = frame["position"] == position
        opportunity[mask] = per_season[mask]
    out["opp_pg"] = opportunity / games
    return out[out["games"] > 0].reset_index(drop=True)


def build_long_table(seasons: list[int], *, refresh: bool = False) -> pd.DataFrame:
    """Season table in the shape `experiments.history_experiment` pairs expect."""
    frames = [
        season_rows(load_stats_csv(season, refresh=refresh)) for season in seasons
    ]
    table = pd.concat(frames, ignore_index=True)
    table["playerName"] = table["name"] + "|" + table["playerId"]
    table["qualified"] = table["games"] >= MIN_GAMES
    table["productionScore"] = table["fppg"]
    return table


def player_profiles(players: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """gsis id -> birth date, draft year and rookie season (missing values dropped)."""
    out: dict[str, dict[str, Any]] = {}
    for row in players.dropna(subset=["gsis_id"]).to_dict("records"):
        profile: dict[str, Any] = {}
        if isinstance(row.get("birth_date"), str):
            profile["born"] = date.fromisoformat(row["birth_date"])
        for source, key in (("draft_year", "draftYear"), ("rookie_season", "rookie")):
            value = row.get(source)
            if value is not None and not pd.isna(value):
                profile[key] = int(value)
        out[row["gsis_id"]] = profile
    return out


def born_by_player(
    table: pd.DataFrame, profiles: dict[str, dict[str, Any]]
) -> dict[tuple[str, str], date]:
    """(playerName key, position) -> birth date, in the shape `add_age` expects."""
    found: dict[tuple[str, str], date] = {}
    for key, position, player_id in table.drop_duplicates(["playerName", "position"])[
        ["playerName", "position", "playerId"]
    ].itertuples(index=False):
        born = profiles.get(player_id, {}).get("born")
        if born is not None:
            found[(key, position)] = born
    return found


def available_seasons(first: int = FIRST_SEASON, last: int = LAST_SEASON) -> list[int]:
    return list(range(first, last + 1))
