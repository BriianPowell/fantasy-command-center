"""Notebook tables and summaries for workbook sections."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from .runbook import GateResult


def match_report_frame(match_report: dict[str, Any]) -> pd.DataFrame:
    entries = match_report.get("entries") or []
    if not entries:
        return pd.DataFrame(
            columns=["position", "playerName", "team", "status", "playerId"]
        )
    return pd.DataFrame(entries)


def match_report_summary(match_report: dict[str, Any]) -> str:
    season = match_report.get("season", "?")
    matched = match_report.get("matched", 0)
    ambiguous = match_report.get("ambiguous", 0)
    unmatched = match_report.get("unmatched", 0)
    return (
        f"season={season} matched={matched} ambiguous={ambiguous} unmatched={unmatched}"
    )


def projection_validation_table(projections: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for pos, block in (projections.get("positions") or {}).items():
        fit = block.get("fit") or {}
        val = block.get("validation") or {}
        rows.append(
            {
                "position": pos,
                "n": block.get("n"),
                "trusted": block.get("trusted"),
                "intercept": fit.get("intercept"),
                "slope": fit.get("slope"),
                "r2": fit.get("r2"),
                "cvImprovement": val.get("cvImprovement"),
                "foldsBeatingBaseline": val.get("foldsBeatingBaseline"),
                "latest_projections": len(block.get("projections") or []),
            }
        )
    return pd.DataFrame(rows)


def evaluate_weight_recompute(
    recompute: dict[str, Any],
    artifact: dict[str, Any],
    *,
    positions: tuple[str, ...] = ("QB", "RB", "WR", "TE"),
    max_weight_delta: float = 0.001,
) -> list[GateResult]:
    results: list[GateResult] = []
    for pos in positions:
        py = recompute["positions"][pos]["weights"]
        saved = artifact["positions"][pos]["weights"]
        deltas = {
            name: abs(py.get(name, 0) - saved.get(name, 0))
            for name in sorted(set(py) | set(saved))
        }
        worst = max(deltas.values()) if deltas else 0.0
        results.append(
            GateResult(
                f"weights_{pos}_recompute",
                worst <= max_weight_delta,
                f"max Δ={worst:.4f} (tolerance {max_weight_delta})",
            )
        )
    return results


def evaluate_fit_recompute(
    recompute: dict[str, Any],
    artifact: dict[str, Any],
    *,
    positions: tuple[str, ...] = ("QB", "RB", "WR", "TE"),
    max_fit_delta: float = 0.02,
) -> list[GateResult]:
    """Gate on intercept/slope match between in-memory rebuild and saved JSON."""
    results: list[GateResult] = []
    for pos in positions:
        py_fit = recompute["positions"][pos]["fit"]
        saved_fit = artifact["positions"][pos]["fit"]
        deltas = {k: abs(py_fit[k] - saved_fit[k]) for k in ("intercept", "slope")}
        ok = deltas["intercept"] <= max_fit_delta and deltas["slope"] <= max_fit_delta
        results.append(
            GateResult(
                f"recompute_{pos}_fit",
                ok,
                f"Δintercept={deltas['intercept']:.4f} "
                f"Δslope={deltas['slope']:.4f} (max {max_fit_delta})",
            )
        )
    return results


def count_generated_exports(path: Path) -> int:
    return path.read_text(encoding="utf-8").count("playerId:")


def generated_export_summary(
    rankings_path: Path, projections_path: Path
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "file": rankings_path.name,
                "present": rankings_path.is_file(),
                "player_rows": count_generated_exports(rankings_path)
                if rankings_path.is_file()
                else 0,
            },
            {
                "file": projections_path.name,
                "present": projections_path.is_file(),
                "player_rows": count_generated_exports(projections_path)
                if projections_path.is_file()
                else 0,
            },
        ]
    )
