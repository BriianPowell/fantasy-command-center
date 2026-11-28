"""Turn validated CSV rows into records."""

from __future__ import annotations

from typing import Any

from fcc_model.row_schemas import (
    AdvancedPlayerRow,
    HistoricalPlayerSeason,
    IngestRowError,
)

from .csv import parse_player_field, to_number

CORE_STAT_KEYS = frozenset(
    {
        "carries",
        "fumblesLost",
        "interceptionsThrown",
        "passingTouchdowns",
        "passingYards",
        "receivingTargets",
        "receivingTouchdowns",
        "receivingYards",
        "receptions",
        "rushingTouchdowns",
        "rushingYards",
        "targetShare",
    }
)
IDENTITY_KEYS = frozenset({"games", "fantasyPoints", "fantasyPointsPerGame"})


def _validated(model, record: dict[str, Any], *, season: str, position: str, line: int):
    """Check a parsed row against its contract; return the original dict."""
    try:
        model.model_validate(record)
    except ValueError as error:
        raise IngestRowError(
            f"{season} {position} row {line}: {record.get('playerName')!r} "
            f"failed validation: {error}"
        ) from error
    return record


def parse_statistics_rows(
    *,
    rows: list[list[str]],
    columns: dict[str, int],
    position: str,
    season: str,
    version: str,
    imported_at: str,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for i in range(1, len(rows)):
        cells = rows[i]
        if len(cells) < 3 or not cells[1]:
            continue
        parsed = parse_player_field(cells[1])
        name = parsed["name"]
        team = parsed["team"]
        games = to_number(cells[columns["games"]])
        fantasy_points = to_number(cells[columns["fantasyPoints"]])
        if not name or games is None or fantasy_points is None:
            continue
        fppg = to_number(cells[columns["fantasyPointsPerGame"]])
        if fppg is None:
            fppg = fantasy_points / games if games > 0 else 0

        record: dict[str, Any] = {
            "playerName": name,
            "team": team,
            "position": position,
            "season": season,
            "games": games,
            "fantasyPoints": fantasy_points,
            "fantasyPointsPerGame": fppg,
            "source": {
                "source": "fantasypros",
                "importedAt": imported_at,
                "version": f"statistics-csv/{version}",
            },
        }
        extras: dict[str, Any] = {}
        for key, index in columns.items():
            if key in IDENTITY_KEYS:
                continue
            value = to_number(cells[index])
            if value is None:
                continue
            if key in CORE_STAT_KEYS:
                record[key] = value
            else:
                extras[key] = value
        if extras:
            record["stats"] = extras
        records.append(
            _validated(
                HistoricalPlayerSeason,
                record,
                season=season,
                position=position,
                line=i + 1,
            )
        )
    return records


def parse_advanced_rows(
    *,
    rows: list[list[str]],
    columns: dict[str, int],
    position: str,
    season: str,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for i in range(1, len(rows)):
        cells = rows[i]
        if len(cells) < 3 or not cells[1]:
            continue
        parsed = parse_player_field(cells[1])
        name = parsed["name"]
        if not name:
            continue
        record: dict[str, Any] = {
            "playerName": name,
            "team": parsed["team"],
            "position": position,
            "season": season,
        }
        for key, index in columns.items():
            value = to_number(cells[index])
            if value is not None:
                record[key] = value
        records.append(
            _validated(
                AdvancedPlayerRow,
                record,
                season=season,
                position=position,
                line=i + 1,
            )
        )
    return records
