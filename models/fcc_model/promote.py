"""Promote model artifacts to src/data/generated/*.ts."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pandas as pd

from .io import write_json_artifact
from .manifest import EXPORT_SCHEMA_VERSION
from .paths import GENERATED_TS, REPO_ROOT
from .sleeper import (
    index_sleeper_players,
    match_sleeper_player,
    resolve_sleeper_players,
)
from .stats import round1

PROJECTION_POSITIONS = frozenset({"QB", "RB", "WR", "TE"})
FULL_SEASON = 17
GENERATOR_NOTE = "models/fcc_model/promote.py"

# Reference league for the exported global `rank` (value over replacement).
# The app recomputes replacement levels from the user's real league settings;
# this only fixes the default board order that ships in the export.
REFERENCE_TEAMS = 12
REFERENCE_STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "K": 1, "DEF": 1}
REFERENCE_FLEX_SLOTS = 1
FLEX_POSITIONS = frozenset({"RB", "WR", "TE"})


def replacement_levels(
    rows: list[dict[str, Any]],
    *,
    teams: int = REFERENCE_TEAMS,
    starters: dict[str, int] | None = None,
    flex_slots: int = REFERENCE_FLEX_SLOTS,
    key: str = "sort_points",
) -> dict[str, float]:
    """Points (`key`) of the best non-starter at each position.

    Starters are teams x slots per position; flex slots go greedily to the best
    remaining RB/WR/TE. A pool shorter than demand falls back to its weakest
    player.
    """
    starters = REFERENCE_STARTERS if starters is None else starters
    points = {
        position: sorted(
            (row[key] for row in rows if row["position"] == position),
            reverse=True,
        )
        for position in starters
    }
    started = {position: teams * count for position, count in starters.items()}
    leftovers = sorted(
        (
            (value, position)
            for position in FLEX_POSITIONS
            if position in points
            for value in points[position][started[position] :]
        ),
        reverse=True,
    )
    for _, position in leftovers[: teams * flex_slots]:
        started[position] += 1
    return {
        position: values[started[position]]
        if len(values) > started[position]
        else values[-1]
        for position, values in points.items()
        if values
    }


def _number(value: Any) -> float | None:
    return None if value is None or pd.isna(value) else float(value)


def season_value_inputs(
    proj_row: dict[str, Any] | None, points_per_game: float | None
) -> tuple[float, float]:
    """Full-health season points and expected games for one player.

    Replacement is judged at full-season rates, and games enter only through
    `value_over_replacement`. K/DEF and unmatched players have no games model
    and count as a full season.
    """
    row = proj_row or {}
    rate = _number(row.get("projectedFantasyPointsPerGame"))
    if rate is None:
        return round1((_number(points_per_game) or 0.0) * FULL_SEASON, 1), float(
            FULL_SEASON
        )
    games = _number(row.get("projectedGames"))
    games = FULL_SEASON if games is None else games
    return round1(rate * FULL_SEASON, 1), min(games, float(FULL_SEASON))


def value_over_replacement(
    full_season_points: float, games: float, level: float
) -> float:
    """Points above a replacement player over the season.

    A manager covers missed games with a replacement player, not zero, so
    `rate x games + replacement rate x (17 - games) - replacement total`
    reduces to the rate edge times the games actually played.
    """
    return round1((full_season_points - level) * games / FULL_SEASON, 1)


def tier_for_position_rank(position_rank: int | None) -> int | None:
    if not position_rank or position_rank < 1:
        return None
    return (position_rank - 1) // 12 + 1


def projection_by_name(
    projections_artifact: dict[str, Any], position: str
) -> dict[str, Any]:
    rows = (
        projections_artifact.get("positions", {})
        .get(position, {})
        .get("projections", [])
    )
    return {row["playerName"]: row for row in rows}


def is_better_ranking_row(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["sort_points"] != b["sort_points"]:
        return a["sort_points"] > b["sort_points"]
    if (a.get("production_score") or 0) != (b.get("production_score") or 0):
        return (a.get("production_score") or 0) > (b.get("production_score") or 0)
    return (a.get("position_rank") or 999) < (b.get("position_rank") or 999)


def dedupe_ranking_rows_by_player_id(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        player_id = row["player_id"]
        existing = best.get(player_id)
        if not existing or is_better_ranking_row(row, existing):
            best[player_id] = row
    return list(best.values())


def dedupe_projection_rows_by_player_id(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        player_id = row["playerId"]
        existing = best.get(player_id)
        if not existing or row["projectedPoints"] > existing["projectedPoints"]:
            best[player_id] = row
    return list(best.values())


def build_app_artifacts(
    scores_artifact: dict[str, Any],
    projections_artifact: dict[str, Any],
    season: str,
    sleeper_index: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    cohort = [
        s
        for s in scores_artifact.get("scores", [])
        if s.get("season") == season and s.get("qualified")
    ]

    match_report: list[dict[str, Any]] = []
    ranking_rows: list[dict[str, Any]] = []
    projection_rows: list[dict[str, Any]] = []

    for player in cohort:
        match = match_sleeper_player(
            player["playerName"],
            player["position"],
            player.get("team"),
            sleeper_index,
        )
        match_report.append(
            {
                "playerName": player["playerName"],
                "position": player["position"],
                "team": player.get("team"),
                "status": match["status"],
                "playerId": match["player_id"],
                "candidates": match["candidates"],
            }
        )
        if not match["player_id"]:
            continue

        proj_row = projection_by_name(projections_artifact, player["position"]).get(
            player["playerName"]
        )
        sort_points = (
            proj_row["projectedPoints"]
            if proj_row
            else round1((player.get("fantasyPointsPerGame") or 0) * 17, 1)
        )
        full_points, games = season_value_inputs(
            proj_row, player.get("fantasyPointsPerGame")
        )
        ranking_rows.append(
            {
                "player_id": match["player_id"],
                "rank": 0,
                "tier": tier_for_position_rank(player.get("positionRank")),
                "position_rank": player.get("positionRank"),
                "position": player["position"],
                "production_score": player.get("productionScore"),
                "sort_points": sort_points,
                "full_season_points": full_points,
                "games": games,
            }
        )

        if player["position"] in PROJECTION_POSITIONS and proj_row:
            projection_rows.append(
                {
                    "playerId": match["player_id"],
                    "projectedPoints": proj_row["projectedPoints"],
                    "floor": proj_row.get("projectedFloor"),
                    "ceiling": proj_row.get("projectedCeiling"),
                    "games": proj_row.get("projectedGames"),
                    "source": "model:point-projections",
                }
            )

    ranking_deduped = dedupe_ranking_rows_by_player_id(ranking_rows)
    projection_deduped = dedupe_projection_rows_by_player_id(projection_rows)
    # Global rank is value over replacement, so a QB's raw point lead does not
    # outrank scarcer positions. Deterministic: VOR desc, then production score
    # desc, then position rank, then id.
    levels = replacement_levels(ranking_deduped, key="full_season_points")
    for row in ranking_deduped:
        row["value_over_replacement"] = value_over_replacement(
            row["full_season_points"], row["games"], levels.get(row["position"], 0)
        )
    ranking_deduped.sort(
        key=lambda row: (
            -row["value_over_replacement"],
            -(row.get("production_score") or 0),
            row.get("position_rank") or 999,
            row["player_id"],
        )
    )
    for index, row in enumerate(ranking_deduped, start=1):
        row["rank"] = index

    rankings = []
    for row in ranking_deduped:
        entry: dict[str, Any] = {
            "playerId": row["player_id"],
            "rank": row["rank"],
            "source": "model:production-score",
        }
        if row.get("tier") is not None:
            entry["tier"] = row["tier"]
        if row.get("position_rank") is not None:
            entry["positionRank"] = row["position_rank"]
        rankings.append(entry)

    return {
        "rankings": rankings,
        "projections": projection_deduped,
        "replacement_levels": levels,
        "match_report": match_report,
        "deduped_ranking_rows": len(ranking_rows) - len(ranking_deduped),
        "deduped_projection_rows": len(projection_rows) - len(projection_deduped),
    }


def _ts_number(value: float | int) -> str:
    """JS-style number literal: 391.0 -> 391, 12.50 -> 12.5."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def serialize_rankings(rankings: list[dict[str, Any]]) -> str:
    lines = []
    for ranking in rankings:
        fields = [
            f"playerId: '{ranking['playerId']}'",
            f"rank: {ranking['rank']}",
        ]
        if ranking.get("tier") is not None:
            fields.append(f"tier: {ranking['tier']}")
        if ranking.get("positionRank") is not None:
            fields.append(f"positionRank: {ranking['positionRank']}")
        fields.append(f"source: '{ranking['source']}'")
        lines.append(f"  {{ {', '.join(fields)} }},")
    return (
        "import type { Ranking } from '../../domain/types'\n\n"
        f"// Generated by {GENERATOR_NOTE} — do not edit by hand.\n"
        "export const modelRankings: Ranking[] = [\n" + "\n".join(lines) + "\n]\n"
    )


def serialize_projections(projections: list[dict[str, Any]]) -> str:
    lines = []
    for projection in projections:
        fields = [
            f"playerId: '{projection['playerId']}'",
            f"projectedPoints: {_ts_number(projection['projectedPoints'])}",
        ]
        if projection.get("floor") is not None:
            fields.append(f"floor: {_ts_number(projection['floor'])}")
        if projection.get("ceiling") is not None:
            fields.append(f"ceiling: {_ts_number(projection['ceiling'])}")
        if projection.get("games") is not None:
            fields.append(f"games: {_ts_number(projection['games'])}")
        fields.append(f"source: '{projection['source']}'")
        lines.append(f"  {{ {', '.join(fields)} }},")
    return (
        "import type { Projection } from '../../domain/types'\n\n"
        f"// Generated by {GENERATOR_NOTE} — do not edit by hand.\n"
        "export const modelProjections: Projection[] = [\n" + "\n".join(lines) + "\n]\n"
    )


MODEL_NOTES_STUB = """import type { PlayerNote } from '../../domain/types'

// Generated by models/fcc_model/promote.py — do not edit by hand.
export const modelNotes: PlayerNote[] = []
"""


def serialize_model_manifest(
    *,
    target_season: str,
    generated_at: str | None,
    matched: int,
    ambiguous: int,
    unmatched: int,
) -> str:
    stamp = (generated_at or "").replace("\\", "")
    return (
        f"// Generated by {GENERATOR_NOTE} — do not edit by hand.\n"
        "export const modelManifest = {\n"
        f"  targetSeason: '{target_season}',\n"
        f"  generatedAt: '{stamp}',\n"
        f"  exportSchemaVersion: {EXPORT_SCHEMA_VERSION},\n"
        "  promote: {\n"
        f"    matched: {matched},\n"
        f"    ambiguous: {ambiguous},\n"
        f"    unmatched: {unmatched},\n"
        "  },\n"
        "} as const\n"
    )


def write_generated_ts(name: str, contents: str) -> Path:
    path = GENERATED_TS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")
    return path.relative_to(REPO_ROOT)


class FormatError(RuntimeError):
    """Generated TypeScript could not be formatted with the repo's prettier."""


def format_generated_ts(paths: list[Path]) -> None:
    """Format promoted files with the web plane's prettier config.

    Generated files are committed and checked by `npm run format:check`, so promote
    is not finished until they match the repo style. Needs `npm install` once.
    """
    npx = shutil.which("npx")
    if npx is None:
        raise FormatError(
            "npx not found; install Node (see .nvmrc) and run `npm install` "
            "so promote can format src/data/generated/."
        )
    result = subprocess.run(
        [npx, "--no-install", "prettier", "--write", *(str(p) for p in paths)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise FormatError(f"prettier failed:\n{result.stdout}{result.stderr}")


def promote_to_prod(
    *,
    scores_artifact: dict[str, Any],
    projections_artifact: dict[str, Any],
    season: str,
    refresh_sleeper: bool = False,
    write_match_report: bool = True,
    format_output: bool = True,
) -> dict[str, Any]:
    """Write match report + src/data/generated/*.ts.

    Same contract as the former `npm run data:promote`.
    """
    sleeper = resolve_sleeper_players(refresh=refresh_sleeper)
    index = index_sleeper_players(sleeper["players"])
    built = build_app_artifacts(scores_artifact, projections_artifact, season, index)

    matched = sum(1 for r in built["match_report"] if r["status"] == "matched")
    ambiguous = sum(1 for r in built["match_report"] if r["status"] == "ambiguous")
    unmatched = sum(1 for r in built["match_report"] if r["status"] == "unmatched")

    if write_match_report:
        write_json_artifact(
            "app_promote_match_report.json",
            {
                "generatedAt": scores_artifact.get("generatedAt"),
                "season": season,
                "sleeperOrigin": sleeper["origin"],
                "matched": matched,
                "ambiguous": ambiguous,
                "unmatched": unmatched,
                "entries": built["match_report"],
            },
        )

    ranking_path = write_generated_ts(
        "modelRankings.ts", serialize_rankings(built["rankings"])
    )
    projection_path = write_generated_ts(
        "modelProjections.ts", serialize_projections(built["projections"])
    )
    notes_path = write_generated_ts("modelNotes.ts", MODEL_NOTES_STUB)
    manifest_path = write_generated_ts(
        "modelManifest.ts",
        serialize_model_manifest(
            target_season=season,
            generated_at=scores_artifact.get("generatedAt"),
            matched=matched,
            ambiguous=ambiguous,
            unmatched=unmatched,
        ),
    )

    if format_output:
        format_generated_ts(
            [REPO_ROOT / p for p in (ranking_path, projection_path, notes_path)]
            + [REPO_ROOT / manifest_path]
        )

    return {
        **built,
        "season": season,
        "matched": matched,
        "ambiguous": ambiguous,
        "unmatched": unmatched,
        "sleeper_origin": sleeper["origin"],
        "paths": {
            "rankings": str(ranking_path),
            "projections": str(projection_path),
            "notes": str(notes_path),
            "manifest": str(manifest_path),
        },
    }
