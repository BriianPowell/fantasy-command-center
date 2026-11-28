"""Scoring format adjustments (standard / half-PPR / PPR)."""

from __future__ import annotations

from typing import Any

from .stats import round1

STANDARD_RULES: dict[str, float] = {
    "pass_yd": 0.04,
    "pass_td": 4,
    "pass_int": -2,
    "rush_yd": 0.1,
    "rush_td": 6,
    "rec": 0,
    "rec_yd": 0.1,
    "rec_td": 6,
    "fum_lost": -2,
}

HALF_PPR_RULES = {**STANDARD_RULES, "rec": 0.5}
PPR_RULES = {**STANDARD_RULES, "rec": 1.0}

RULES_BY_SCORING_TYPE = {
    "standard": STANDARD_RULES,
    "half_ppr": HALF_PPR_RULES,
    "ppr": PPR_RULES,
}

SCORING_LABELS = {
    "standard": "standard (default)",
    "half_ppr": "half PPR",
    "ppr": "full PPR",
}

RULE_KEYS: list[tuple[str, str]] = [
    ("passingYards", "pass_yd"),
    ("passingTouchdowns", "pass_td"),
    ("interceptionsThrown", "pass_int"),
    ("rushingYards", "rush_yd"),
    ("rushingTouchdowns", "rush_td"),
    ("receptions", "rec"),
    ("receivingYards", "rec_yd"),
    ("receivingTouchdowns", "rec_td"),
    ("fumblesLost", "fum_lost"),
]

RECOMPUTABLE_POSITIONS = frozenset({"QB", "RB", "WR", "TE"})


def rules_for_scoring_type(scoring_type: str) -> dict[str, float] | None:
    return RULES_BY_SCORING_TYPE.get(scoring_type)


def compute_scoring_delta(record: dict[str, Any], rules: dict[str, float]) -> float:
    total = 0.0
    for stat_key, rule_key in RULE_KEYS:
        stat_value = float(record.get(stat_key) or 0)
        standard_rate = STANDARD_RULES.get(rule_key, 0.0)
        target_rate = rules.get(rule_key, standard_rate)
        total += stat_value * (target_rate - standard_rate)
    return total


def apply_scoring_rules(
    players: list[dict[str, Any]], rules: dict[str, float] | None
) -> list[dict[str, Any]]:
    if rules is None:
        return players
    out: list[dict[str, Any]] = []
    for record in players:
        if record.get("position") not in RECOMPUTABLE_POSITIONS:
            out.append(record)
            continue
        delta = compute_scoring_delta(record, rules)
        if delta == 0:
            out.append(record)
            continue
        fantasy_points = round1(float(record.get("fantasyPoints") or 0) + delta, 1)
        games = int(record.get("games") or 0)
        fppg = round1(fantasy_points / games, 1) if games > 0 else 0.0
        updated = {
            **record,
            "fantasyPoints": fantasy_points,
            "fantasyPointsPerGame": fppg,
        }
        out.append(updated)
    return out
