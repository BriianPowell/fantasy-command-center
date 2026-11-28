"""Versioned column contract (`schema_reports.json`)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fcc_model.artifact_schemas import SchemaBundle

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema_reports.json"


@lru_cache(maxsize=1)
def _bundle() -> dict[str, Any]:
    raw = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    SchemaBundle.model_validate(raw)  # fail fast on a malformed contract
    return raw


def position_by_token() -> dict[str, str]:
    return dict(_bundle()["POSITION_BY_TOKEN"])


def reports() -> list[dict[str, Any]]:
    return list(_bundle()["REPORTS"])


def get_report(report_id: str) -> dict[str, Any]:
    for entry in reports():
        if entry["id"] == report_id:
            return entry
    raise ValueError(f"Unknown report id: {report_id}")


def file_name_for(report: dict[str, Any]) -> str:
    token = report["token"]
    if report["kind"] == "statistics":
        return f"FantasyPros_Fantasy_Football_Statistics_{token}.csv"
    return f"FantasyPros_Fantasy_Football_Advanced_Stats_Report_{token}.csv"


def _same_header(expected: list[str], actual: list[str]) -> bool:
    return len(expected) == len(actual) and all(
        a == b for a, b in zip(expected, actual, strict=True)
    )


def _describe_drift(expected: list[str], actual: list[str]) -> str:
    limit = max(len(expected), len(actual))
    for index in range(limit):
        exp = expected[index] if index < len(expected) else "(none)"
        act = actual[index] if index < len(actual) else "(none)"
        if exp != act:
            return f"column {index}: expected {exp!r}, found {act!r}"
    return "headers differ in length only"


def match_header(report: dict[str, Any], actual_header: list[str]) -> dict[str, Any]:
    for candidate in report["versions"]:
        if _same_header(candidate["header"], actual_header):
            return {
                "matched": True,
                "version": candidate["version"],
                "columns": candidate["columns"],
            }
    newest = report["versions"][-1]
    return {
        "matched": False,
        "expectedColumnCount": len(newest["header"]),
        "actualColumnCount": len(actual_header),
        "detail": _describe_drift(newest["header"], actual_header),
    }
