"""Deterministic synthetic FantasyPros CSVs for end-to-end pipeline tests.

Generated from the real column contract (`ingest/schema_reports.json`) so it can
never drift from the importer, and contains no vendor data. Each player has a
stable "skill" across seasons plus small yearly noise, so production scores
genuinely predict next-season points and the projection gates can pass.
"""

from __future__ import annotations

import random
from pathlib import Path

from fcc_model.ingest.schema import file_name_for, reports

TEAMS = [
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE",
    "DAL", "DEN", "DET", "GB", "HOU", "IND", "JAX", "KC",
    "LAC", "LAR", "LV", "MIA", "MIN", "NE", "NO", "NYG",
    "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS",
]  # fmt: skip

# Rough per-position scale for the "volume" columns (multiplied by skill 0..1).
VOLUME = {
    "passAttempts": 650,
    "passingYards": 4800,
    "passingTouchdowns": 38,
    "interceptionsThrown": 14,
    "carries": 280,
    "rushAttempts": 280,
    "rushingYards": 1300,
    "rushingTouchdowns": 12,
    "receivingTargets": 150,
    "targets": 150,
    "receptions": 100,
    "receivingYards": 1300,
    "receivingTouchdowns": 10,
    "fumblesLost": 3,
    "fieldGoalsMade": 30,
    "fieldGoalsAttempted": 36,
    "extraPointsMade": 40,
    "sacks": 45,
    "interceptions": 18,
    "fumbleRecoveries": 12,
    "forcedFumbles": 14,
    "defensiveTouchdowns": 3,
    "safeties": 1,
    "specialTeamsTouchdowns": 1,
    "sacksTaken": 40,
    "knockdowns": 80,
    "hurries": 90,
    "blitzes": 120,
    "yardsBeforeContact": 600,
    "yardsAfterContact": 700,
}
PER_ATTEMPT = {"yardsBeforeContactPerAttempt": 2.2, "yardsAfterContactPerAttempt": 2.6}
PERCENT = {"targetShare", "fieldGoalPct"}


def _player_name(position: str, index: int) -> str:
    return f"{position} Player {index:03d}"


def _cell(key: str, skill: float, games: float, rng: random.Random) -> str:
    if key == "games":
        return str(int(games))
    if key == "fantasyPoints":
        return f"{(40 + 260 * skill) * games / 17:.1f}"
    if key == "fantasyPointsPerGame":
        return f"{(40 + 260 * skill) / 17:.1f}"
    if key == "pocketTime":
        return f"{2.2 + 0.8 * skill:.2f}"
    if key in PERCENT:
        return f"{4 + 22 * skill:.1f}%"
    if key in PER_ATTEMPT:
        return f"{PER_ATTEMPT[key] * (0.7 + 0.6 * skill):.2f}"
    scale = VOLUME.get(key, 100)
    return str(round(scale * (0.15 + 0.85 * skill) * (0.95 + 0.1 * rng.random())))


def _player_cell(report: dict, name: str, team: str) -> str:
    # Statistics: "Name (TEAM)" in quoted CSV. Advanced: "Name   TEAM".
    return f"{name} ({team})" if report["kind"] == "statistics" else f"{name}   {team}"


def _render(report: dict, rows: list[list[str]]) -> str:
    header = report["versions"][0]["header"]
    if report["kind"] == "advanced":
        lines = [",".join(header)] + [",".join(r) for r in rows]
    else:
        lines = [",".join(f'"{c}"' for c in header)] + [
            ",".join(f'"{c}"' for c in r) for r in rows
        ]
    return "\r\n".join(lines) + "\r\n"


def write_synthetic_source(root: Path, seasons: list[str], *, seed: int = 7) -> None:
    """Write `<root>/<season>/<report>.csv` for every report in the contract."""
    for season in seasons:
        season_dir = root / season
        season_dir.mkdir(parents=True, exist_ok=True)
        rng = random.Random(f"{seed}:{season}")
        for report in reports():
            version = report["versions"][0]
            columns = version["columns"]
            width = len(version["header"])
            count = report["rows"]["min"]
            position = report["token"]
            rows: list[list[str]] = []
            for i in range(count):
                # Stable per-player skill across seasons; rank 1 is the best player.
                base = 1 - i / max(count - 1, 1)
                skill = min(1.0, max(0.0, base + rng.uniform(-0.04, 0.04)))
                games = 17 if skill > 0.15 else 12
                team = TEAMS[i % len(TEAMS)]
                name = (
                    f"{team} Defense"
                    if position == "DST"
                    else _player_name(position, i)
                )
                cells = ["0"] * width
                cells[0] = str(i + 1)
                cells[1] = _player_cell(report, name, team)
                for key, index in columns.items():
                    cells[index] = _cell(key, skill, games, rng)
                rows.append(cells)
            (season_dir / file_name_for(report)).write_text(
                _render(report, rows), encoding="utf-8"
            )
