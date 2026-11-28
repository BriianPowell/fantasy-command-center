"""Pre-flight checks for a season's raw exports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .csv import parse_csv_rows
from .schema import file_name_for, match_header, reports


def _level_for(status: str, required: bool) -> str:
    if status == "ok":
        return "ok"
    if status == "row-count":
        return "warn"
    if status == "missing" and not required:
        return "warn"
    return "error"


def check_report_file(
    root: Path, season: str, report: dict[str, Any]
) -> dict[str, Any]:
    file_name = file_name_for(report)
    file_path = root / season / file_name
    base = {
        "id": report["id"],
        "fileName": file_name,
        "filePath": str(file_path),
        "required": report["required"],
    }

    if not file_path.is_file():
        status = "missing"
        return {
            **base,
            "status": status,
            "level": _level_for(status, report["required"]),
            "message": "file not found",
        }

    stats = file_path.stat()
    if stats.st_size == 0:
        return {
            **base,
            "status": "empty",
            "level": "error",
            "message": "file is 0 bytes",
        }

    online_only = stats.st_blocks == 0

    try:
        rows = parse_csv_rows(file_path.read_text(encoding="utf-8"))
    except OSError as error:
        msg = (
            "could not read (file is online-only in Nextcloud; "
            f"open the folder to download it): {error}"
            if online_only
            else f"could not read: {error}"
        )
        return {**base, "status": "unreadable", "level": "error", "message": msg}

    if not rows:
        return {**base, "status": "empty", "level": "error", "message": "no rows"}

    header_match = match_header(report, rows[0])
    if not header_match["matched"]:
        return {
            **base,
            "status": "header-drift",
            "level": "error",
            "message": (
                "header does not match any known schema version "
                f"(expected {header_match['expectedColumnCount']} columns, "
                f"found {header_match['actualColumnCount']}) — {header_match['detail']}"
            ),
        }

    row_count = len(rows) - 1
    row_bounds = report["rows"]
    out_of_range = row_count < row_bounds["min"] or row_count > row_bounds["max"]
    status = "row-count" if out_of_range else "ok"
    return {
        **base,
        "status": status,
        "level": "warn" if out_of_range else "ok",
        "version": header_match["version"],
        "rowCount": row_count,
        "onlineOnly": online_only,
        "message": (
            f"{row_count} rows is outside the expected "
            f"{row_bounds['min']}-{row_bounds['max']}"
            if out_of_range
            else f"{row_count} rows, schema {header_match['version']}"
        ),
        "rows": rows,
        "columns": header_match["columns"],
    }


def summarize_check(check: dict[str, Any]) -> dict[str, Any]:
    summary = dict(check)
    summary.pop("rows", None)
    summary.pop("columns", None)
    return summary


def validate_season(root: Path, season: str) -> dict[str, Any]:
    files = [check_report_file(root, season, report) for report in reports()]
    return {
        "season": season,
        "files": files,
        "errorCount": sum(1 for f in files if f["level"] == "error"),
        "warnCount": sum(1 for f in files if f["level"] == "warn"),
        "ok": all(f["level"] != "error" for f in files),
    }
