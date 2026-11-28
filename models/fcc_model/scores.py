"""Production scores 0-100."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd

from .scoring import SCORING_LABELS, apply_scoring_rules, rules_for_scoring_type
from .specs import POSITION_SPECS
from .stats import naive_sum, percentile_scores, ranks_descending, round1


def _metric_value(spec_entry: dict[str, Any], row: dict[str, Any]) -> float:
    return float(spec_entry["value"](row))


def score_cohort(
    records: list[dict[str, Any]], spec: dict[str, Any]
) -> list[dict[str, Any]]:
    min_games = spec["minGames"]
    qualified = [r for r in records if (r.get("games") or 0) >= min_games]
    entries = list(spec["metrics"].items())

    by_metric: dict[str, list[float]] = {}
    for name, metric in entries:
        by_metric[name] = percentile_scores(
            [_metric_value(metric, record) for record in qualified]
        )

    totals = [
        naive_sum(by_metric[name][i] * metric["weight"] for name, metric in entries)
        for i in range(len(qualified))
    ]
    ranks = ranks_descending(totals)

    scored: list[dict[str, Any]] = []
    for i, record in enumerate(qualified):
        scored.append(
            {
                "playerName": record["playerName"],
                "team": record.get("team"),
                "position": record["position"],
                "season": record["season"],
                "games": record["games"],
                "fantasyPoints": record.get("fantasyPoints"),
                "fantasyPointsPerGame": record.get("fantasyPointsPerGame"),
                "productionScore": round1(totals[i], 1),
                "positionRank": ranks[i],
                "qualified": True,
                "components": {
                    name: round1(by_metric[name][i], 1) for name, _ in entries
                },
            }
        )

    unqualified = [
        {
            "playerName": record["playerName"],
            "team": record.get("team"),
            "position": record["position"],
            "season": record["season"],
            "games": record.get("games"),
            "fantasyPoints": record.get("fantasyPoints"),
            "fantasyPointsPerGame": record.get("fantasyPointsPerGame"),
            "productionScore": None,
            "positionRank": None,
            "qualified": False,
            "note": f"fewer than {min_games} games",
        }
        for record in records
        if (record.get("games") or 0) < min_games
    ]
    return scored + unqualified


def build_production_scores(
    players: list[dict[str, Any]], *, scoring_rules: dict[str, float] | None = None
) -> list[dict[str, Any]]:
    rated = apply_scoring_rules(players, scoring_rules) if scoring_rules else players
    cohorts: dict[str, list[dict[str, Any]]] = {}
    for player in rated:
        position = player.get("position")
        if position not in POSITION_SPECS:
            continue
        key = f"{player['season']}|{position}"
        cohorts.setdefault(key, []).append(player)

    scores: list[dict[str, Any]] = []
    for key, records in cohorts.items():
        position = key.split("|", 1)[1]
        scores.extend(score_cohort(records, POSITION_SPECS[position]))

    return sorted(
        scores,
        key=lambda row: (
            row["season"],
            row["position"],
            row["positionRank"] if row["positionRank"] is not None else 10**9,
        ),
    )


def weights_metadata() -> dict[str, Any]:
    return {
        position: {
            "minGames": spec["minGames"],
            "metrics": {
                name: metric["weight"] for name, metric in spec["metrics"].items()
            },
        }
        for position, spec in POSITION_SPECS.items()
    }


def build_scores_artifact(
    players: list[dict[str, Any]],
    seasons: list[str],
    *,
    scoring: str = "standard",
    generated_at: str | None = None,
) -> dict[str, Any]:
    rules = rules_for_scoring_type(scoring)
    if rules is None and scoring != "standard":
        raise ValueError(f"Unknown scoring type: {scoring}")
    use_rules = rules if scoring != "standard" else None
    scores = build_production_scores(players, scoring_rules=use_rules)
    qualified = [s for s in scores if s.get("qualified")]
    stamp = generated_at or datetime.now(UTC).isoformat().replace("+00:00", "Z")
    label = SCORING_LABELS.get(scoring, scoring)
    return {
        "generatedAt": stamp,
        "seasons": seasons,
        "scoring": label,
        "weights": weights_metadata(),
        "scoredCount": len(qualified),
        "unscoredCount": len(scores) - len(qualified),
        "scores": scores,
    }


def build_scores_from_historical(
    players_df: pd.DataFrame, seasons: list[str], *, scoring: str = "standard"
) -> dict[str, Any]:
    players = players_df.to_dict(orient="records")
    filtered = [p for p in players if str(p.get("season")) in seasons]
    return build_scores_artifact(filtered, seasons, scoring=scoring)
