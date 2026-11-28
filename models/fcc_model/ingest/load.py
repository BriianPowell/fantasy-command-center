"""One read path for check, import, and downstream model scripts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fcc_model.row_schemas import IngestRowError

from .parse import parse_advanced_rows, parse_statistics_rows
from .schema import reports
from .source import list_seasons, resolve_source_root
from .validate import summarize_check, validate_season


class NoSeasonsError(Exception):
    pass


def load_season_data(
    *,
    source_arg: str | None = None,
    seasons: list[str] | None = None,
    imported_at: str | None = None,
) -> dict[str, Any]:
    stamp = imported_at or datetime.now(UTC).isoformat()
    root, origin = resolve_source_root(source_arg=source_arg)

    available = list_seasons(root)
    selected = [s for s in available if s in seasons] if seasons else available
    if not selected:
        if seasons:
            raise NoSeasonsError(
                "None of the requested seasons exist. "
                f"Available: {', '.join(available) or '(none)'}"
            )
        raise NoSeasonsError(f"No <season> subfolders found in {root}.")

    players: list[dict[str, Any]] = []
    advanced: list[dict[str, Any]] = []
    manifest_seasons: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for season in selected:
        result = validate_season(root, season)
        for check in result["files"]:
            if check["level"] == "error":
                errors.append(
                    {"season": season, "id": check["id"], "message": check["message"]}
                )
                continue
            if not check.get("rows"):
                continue
            report = next(r for r in reports() if r["id"] == check["id"])
            shared = {
                "rows": check["rows"],
                "columns": check["columns"],
                "position": report["position"],
                "season": season,
            }
            try:
                if report["kind"] == "statistics":
                    players.extend(
                        parse_statistics_rows(
                            **shared,
                            version=check["version"],
                            imported_at=stamp,
                        )
                    )
                else:
                    advanced.extend(parse_advanced_rows(**shared))
            except IngestRowError as error:
                errors.append(
                    {"season": season, "id": check["id"], "message": str(error)}
                )
        manifest_seasons.append(
            {"season": season, "files": [summarize_check(c) for c in result["files"]]}
        )

    return {
        "root": str(root),
        "origin": origin,
        "available": available,
        "seasons": selected,
        "players": players,
        "advanced": advanced,
        "manifestSeasons": manifest_seasons,
        "errors": errors,
        "errorCount": len(errors),
        "importedAt": stamp,
    }
