"""nflverse season stats as an alternative player-season source (QB/RB/WR/TE).

Produces the same records as the FantasyPros statistics importer
(`HistoricalPlayerSeason`), plus nflverse's stable `playerId` (the gsis id Sleeper also
carries), so the pipeline could read either source. Points are the FantasyPros
standard scoring the shipped model uses: nflverse `fantasy_points` with one point per
interception added back (see `long_history.standard_points`).

Output goes to a side artifact, `historical_player_seasons_nflverse.json`, that the
pipeline does not read. Kickers and team defenses are not covered: nflverse reports
no fantasy points for kickers and defenses are a separate team file, so those
positions stay on FantasyPros until their own adapters exist. `compare_sources`
shows how closely the two sources agree before anything is switched.

Access goes through `nflreadpy`, the official nflverse Python package.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import nflreadpy
import pandas as pd

from .long_history import standard_points
from .names import normalize_name, strip_generational_suffix
from .row_schemas import HistoricalPlayerSeason, SourceStamp

POSITIONS = ("QB", "RB", "WR", "TE")
SOURCE_NAME = "nflverse"
SOURCE_VERSION = "stats_player_reg/v1"
TOP_N = {"QB": 24, "RB": 48, "WR": 60, "TE": 24}


def fetch_player_stats(seasons: list[int]) -> pd.DataFrame:
    """Regular-season player totals for `seasons`, as pandas."""
    return nflreadpy.load_player_stats(seasons, summary_level="reg").to_pandas()


def _number(value: Any) -> float | None:
    return None if pd.isna(value) else float(value)


def stats_to_records(
    stats: pd.DataFrame, *, imported_at: str | None = None
) -> list[dict[str, Any]]:
    """Validated, camelCase records (one per player-season) from raw nflverse stats."""
    stamp = SourceStamp(
        source=SOURCE_NAME,
        imported_at=imported_at or datetime.now(UTC).isoformat(),
        version=SOURCE_VERSION,
    )
    frame = stats[stats["position"].isin(POSITIONS) & (stats["games"] > 0)].copy()
    frame["standardPoints"] = standard_points(frame)
    frame = frame.sort_values("games", ascending=False).drop_duplicates(
        ["player_id", "season"]
    )
    records: list[dict[str, Any]] = []
    for row in frame.sort_values(["season", "position", "player_id"]).to_dict(
        "records"
    ):
        games = float(row["games"])
        points = float(row["standardPoints"])
        fumbles = sum(
            row.get(col) or 0
            for col in (
                "rushing_fumbles_lost",
                "receiving_fumbles_lost",
                "sack_fumbles_lost",
            )
        )
        record = HistoricalPlayerSeason(
            player_name=row["player_display_name"],
            player_id=row["player_id"],
            team=row["recent_team"] if isinstance(row["recent_team"], str) else None,
            position=row["position"],
            season=str(int(row["season"])),
            games=games,
            fantasy_points=round(points, 1),
            fantasy_points_per_game=round(points / games, 1),
            source=stamp,
            carries=_number(row["carries"]),
            fumbles_lost=float(fumbles),
            interceptions_thrown=_number(row["passing_interceptions"]),
            passing_touchdowns=_number(row["passing_tds"]),
            passing_yards=_number(row["passing_yards"]),
            receiving_targets=_number(row["targets"]),
            receiving_touchdowns=_number(row["receiving_tds"]),
            receiving_yards=_number(row["receiving_yards"]),
            receptions=_number(row["receptions"]),
            rushing_touchdowns=_number(row["rushing_tds"]),
            rushing_yards=_number(row["rushing_yards"]),
            target_share=_number(row["target_share"]),
        )
        records.append(record.model_dump(by_alias=True, exclude_none=True))
    return records


def build_artifact(
    stats: pd.DataFrame, seasons: list[int], *, imported_at: str | None = None
) -> dict[str, Any]:
    stamp = imported_at or datetime.now(UTC).isoformat()
    records = stats_to_records(stats[stats["season"].isin(seasons)], imported_at=stamp)
    return {
        "generatedAt": stamp,
        "seasons": [str(season) for season in sorted(seasons)],
        "recordCount": len(records),
        "records": records,
    }


def _match_key(name: str) -> str:
    """Name key that ignores suffixes (Jr./III) and punctuation."""
    return normalize_name(strip_generational_suffix(name))


def compare_sources(
    nflverse: list[dict[str, Any]], fantasypros: list[dict[str, Any]]
) -> pd.DataFrame:
    """Per season and position: coverage, points agreement, and top-N overlap.

    Rows are matched on (name without suffix, position, season). `top_overlap` is how
    many of the FantasyPros top-N (by season points) are also in the nflverse top-N.
    """
    nfl = pd.DataFrame(nflverse)
    fp = pd.DataFrame(fantasypros)
    fp = fp[fp["position"].isin(POSITIONS)]
    for frame in (nfl, fp):
        frame["key"] = frame["playerName"].map(_match_key)
    keys = ["key", "position", "season"]
    joined = fp.merge(nfl, on=keys, suffixes=("_fp", "_nfl"))
    rows = []
    for (season, position), group in fp.groupby(["season", "position"]):
        both = joined[(joined["season"] == season) & (joined["position"] == position)]
        size = TOP_N[str(position)]
        fp_top = set(group.nlargest(size, "fantasyPoints")["key"])
        nfl_group = nfl[(nfl["season"] == season) & (nfl["position"] == position)]
        nfl_top = set(nfl_group.nlargest(size, "fantasyPoints")["key"])
        diff = (both["fantasyPoints_nfl"] - both["fantasyPoints_fp"]).abs()
        rows.append(
            {
                "season": season,
                "position": position,
                "fantasypros": len(group),
                "nflverse": len(nfl_group),
                "matched": len(both),
                "mean_abs_diff": round(float(diff.mean()), 2) if len(both) else None,
                "max_abs_diff": round(float(diff.max()), 1) if len(both) else None,
                "top_overlap": f"{len(fp_top & nfl_top)}/{size}",
            }
        )
    return pd.DataFrame(rows)
