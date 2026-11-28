"""Position metric definitions for production scoring (canonical in Python)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Row = dict[str, Any]
MetricValue = Callable[[Row], float]


def per_game(field: str) -> MetricValue:
    def value(row: Row) -> float:
        games = row.get("games") or 0
        if games <= 0:
            return 0.0
        return float(row.get(field) or 0) / games

    return value


def stat_per_game(field: str) -> MetricValue:
    """Nested `stats` object (K / DST) per-game rate."""

    def value(row: Row) -> float:
        games = row.get("games") or 0
        if games <= 0:
            return 0.0
        stats = row.get("stats") or {}
        return float(stats.get(field) or 0) / games

    return value


def takeaways_per_game(row: Row) -> float:
    games = row.get("games") or 0
    if games <= 0:
        return 0.0
    stats = row.get("stats") or {}
    takeaways = float(stats.get("interceptions") or 0) + float(
        stats.get("fumbleRecoveries") or 0
    )
    return takeaways / games


def touchdowns_per_game(row: Row) -> float:
    games = row.get("games") or 0
    if games <= 0:
        return 0.0
    rush = row.get("rushingTouchdowns") or 0
    rec = row.get("receivingTouchdowns") or 0
    return (rush + rec) / games


WR_METRICS: dict[str, dict[str, Any]] = {
    "fantasyPointsPerGame": {
        "weight": 0.989,
        "value": lambda r: float(r["fantasyPointsPerGame"]),
    },
    "receivingYardsPerGame": {"weight": 0, "value": per_game("receivingYards")},
    "receptionsPerGame": {"weight": 0.003, "value": per_game("receptions")},
    "receivingTouchdownsPerGame": {
        "weight": 0,
        "value": per_game("receivingTouchdowns"),
    },
    "targetShare": {
        "weight": 0.008,
        "value": lambda r: float(r.get("targetShare") or 0),
    },
}

# Hand-tuned metric weights (re-validate with data:weights before changing).
POSITION_SPECS: dict[str, dict[str, Any]] = {
    "QB": {
        "minGames": 6,
        "metrics": {
            "fantasyPointsPerGame": {
                "weight": 0.969,
                "value": lambda r: float(r["fantasyPointsPerGame"]),
            },
            "passingYardsPerGame": {"weight": 0, "value": per_game("passingYards")},
            "passingTouchdownsPerGame": {
                "weight": 0.004,
                "value": per_game("passingTouchdowns"),
            },
            "rushingYardsPerGame": {"weight": 0.021, "value": per_game("rushingYards")},
            "rushingTouchdownsPerGame": {
                "weight": 0.006,
                "value": per_game("rushingTouchdowns"),
            },
        },
    },
    "RB": {
        "minGames": 6,
        "metrics": {
            "fantasyPointsPerGame": {
                "weight": 0.995,
                "value": lambda r: float(r["fantasyPointsPerGame"]),
            },
            "rushingYardsPerGame": {"weight": 0.001, "value": per_game("rushingYards")},
            "touchdownsPerGame": {"weight": 0, "value": touchdowns_per_game},
            "receptionsPerGame": {"weight": 0.002, "value": per_game("receptions")},
            "receivingYardsPerGame": {
                "weight": 0.002,
                "value": per_game("receivingYards"),
            },
        },
    },
    "WR": {"minGames": 6, "metrics": WR_METRICS},
    "TE": {
        "minGames": 6,
        "metrics": {
            "fantasyPointsPerGame": {
                "weight": 0.99,
                "value": WR_METRICS["fantasyPointsPerGame"]["value"],
            },
            "receivingYardsPerGame": {
                "weight": 0.002,
                "value": WR_METRICS["receivingYardsPerGame"]["value"],
            },
            "receptionsPerGame": {
                "weight": 0.001,
                "value": WR_METRICS["receptionsPerGame"]["value"],
            },
            "receivingTouchdownsPerGame": {
                "weight": 0,
                "value": WR_METRICS["receivingTouchdownsPerGame"]["value"],
            },
            "targetShare": {
                "weight": 0.007,
                "value": WR_METRICS["targetShare"]["value"],
            },
        },
    },
    "K": {
        "minGames": 8,
        "metrics": {
            "fantasyPointsPerGame": {
                "weight": 0.6,
                "value": lambda r: float(r["fantasyPointsPerGame"]),
            },
            "fieldGoalsMadePerGame": {
                "weight": 0.25,
                "value": stat_per_game("fieldGoalsMade"),
            },
            "longFieldGoalsPerGame": {
                "weight": 0.15,
                "value": stat_per_game("fieldGoals50plus"),
            },
        },
    },
    "DEF": {
        "minGames": 1,
        "metrics": {
            "fantasyPointsPerGame": {
                "weight": 0.55,
                "value": lambda r: float(r["fantasyPointsPerGame"]),
            },
            "sacksPerGame": {"weight": 0.25, "value": stat_per_game("sacks")},
            "takeawaysPerGame": {"weight": 0.2, "value": takeaways_per_game},
        },
    },
}

SCORED_POSITIONS = tuple(POSITION_SPECS.keys())
VALIDATED_POSITIONS = ("QB", "RB", "WR", "TE")
ANCHOR_METRIC = "fantasyPointsPerGame"
