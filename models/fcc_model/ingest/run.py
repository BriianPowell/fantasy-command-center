"""CLI bodies for `fcc check` and `fcc import`."""

from __future__ import annotations

import sys

from fcc_model.io import write_json_artifact

from .load import NoSeasonsError, load_season_data
from .source import SourceResolutionError, list_seasons, resolve_source_root
from .validate import summarize_check, validate_season

POSITION_ORDER = ["QB", "RB", "WR", "TE", "K", "DEF"]
MARKS = {"ok": "  ok  ", "warn": " warn ", "error": "ERROR "}


def _describe_season(players: list, season: str) -> str:
    counts: dict[str, int] = {}
    for player in players:
        if player["season"] != season:
            continue
        pos = player["position"]
        counts[pos] = counts.get(pos, 0) + 1
    return ", ".join(f"{pos} {counts[pos]}" for pos in POSITION_ORDER if pos in counts)


def run_check(*, source_arg: str | None, seasons: list[str] | None) -> int:
    try:
        root, origin = resolve_source_root(source_arg=source_arg)
    except SourceResolutionError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Source: {root}  ({origin})\n")
    available = list_seasons(root)
    if not available:
        print(f"No <season> subfolders found in {root}.", file=sys.stderr)
        return 1

    selected = [s for s in available if s in seasons] if seasons else available
    if seasons and not selected:
        print(
            f"None of the requested seasons exist. Available: {', '.join(available)}",
            file=sys.stderr,
        )
        return 1

    total_errors = 0
    total_warnings = 0
    for season in selected:
        result = validate_season(root, season)
        total_errors += result["errorCount"]
        total_warnings += result["warnCount"]
        print(season)
        for file in result["files"]:
            summary = summarize_check(file)
            optional = (
                " (optional)"
                if summary.get("required") is False
                and summary.get("status") == "missing"
                else ""
            )
            online = " [online-only until read]" if summary.get("onlineOnly") else ""
            mark = MARKS.get(summary["level"], "      ")
            print(
                f"  {mark} {summary['id']:<16} {summary['message']}{optional}{online}"
            )
        print()

    print(
        f"Checked {len(selected)} season(s): {total_warnings} warning(s), "
        f"{total_errors} error(s)."
    )
    if total_errors > 0:
        print("Fix errors before importing.", file=sys.stderr)
        return 1
    return 0


def run_import(
    *, source_arg: str | None, seasons: list[str] | None, force: bool
) -> int:
    try:
        data = load_season_data(source_arg=source_arg, seasons=seasons)
    except SourceResolutionError as error:
        print(error, file=sys.stderr)
        return 1
    except NoSeasonsError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Source: {data['root']}  ({data['origin']})\n")
    for error in data["errors"]:
        print(f"  ERROR {error['season']} {error['id']}: {error['message']}")
    for season in data["seasons"]:
        print(f"{season}: {_describe_season(data['players'], season)}")

    if data["errorCount"] > 0 and not force:
        print(
            f"\n{data['errorCount']} validation error(s). Nothing written. "
            "Run `fcc check` for detail, or re-run with --force to import anyway.",
            file=sys.stderr,
        )
        return 1

    paths = write_import_artifacts(data)
    print(
        f"\nWrote {paths['historical_player_seasons.json']} "
        f"({len(data['players'])} records)"
    )
    print(f"Wrote {paths['ingest_manifest.json']}")
    print(
        f"Wrote {paths['advanced_player_rows.json']} "
        f"({len(data['advanced'])} advanced rows)"
    )
    return 0


def write_import_artifacts(data: dict) -> dict[str, str]:
    """Persist ingest outputs (shared by CLI and `fcc build`)."""
    seasons_path = write_json_artifact(
        "historical_player_seasons.json",
        {
            "generatedAt": data["importedAt"],
            "seasons": data["seasons"],
            "recordCount": len(data["players"]),
            "records": data["players"],
        },
    )
    manifest_path = write_json_artifact(
        "ingest_manifest.json",
        {
            "generatedAt": data["importedAt"],
            "source": {"root": data["root"], "origin": data["origin"]},
            "seasons": data["manifestSeasons"],
        },
    )
    advanced_path = write_json_artifact(
        "advanced_player_rows.json",
        {
            "generatedAt": data["importedAt"],
            "source": {"root": data["root"], "origin": data["origin"]},
            "seasons": data["seasons"],
            "recordCount": len(data["advanced"]),
            "records": data["advanced"],
        },
    )
    return {
        "historical_player_seasons.json": seasons_path,
        "ingest_manifest.json": manifest_path,
        "advanced_player_rows.json": advanced_path,
    }
