"""Join scores + projections + optional Sleeper ids into one model cohort table."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .promote import (
    build_app_artifacts,
    replacement_levels,
    season_value_inputs,
    value_over_replacement,
)
from .stats import round1


def build_projection_lookup(projections_artifact: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for position, block in (projections_artifact.get("positions") or {}).items():
        rows.extend(
            {"position": position, **row} for row in block.get("projections") or []
        )
    return pd.DataFrame(rows)


def build_model_cohort(
    scores: pd.DataFrame,
    projections_artifact: dict[str, Any],
    season: str,
    *,
    sleeper_index: dict[str, list[dict[str, Any]]] | None = None,
    scores_artifact: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """One row per qualified vendor player.

    Carries scores, projections, and global/position rank. `modelRank` orders by
    value over replacement (see `promote.replacement_levels`), not raw points.
    """
    cohort = scores[
        (scores["season"] == season) & (scores["qualified"].astype(bool))
    ].copy()
    proj_lookup = build_projection_lookup(projections_artifact)

    def attach_projections(row: pd.Series) -> dict[str, Any]:
        hits = proj_lookup[
            (proj_lookup["playerName"] == row["playerName"])
            & (proj_lookup["position"] == row["position"])
        ]
        if hits.empty:
            return {}
        hit = hits.iloc[0]
        return {
            "projectedFantasyPointsPerGame": hit.get("projectedFantasyPointsPerGame"),
            "projectedPoints": hit.get("projectedPoints"),
            "projectedGames": hit.get("projectedGames"),
            "projectedFloor": hit.get("projectedFloor"),
            "projectedCeiling": hit.get("projectedCeiling"),
        }

    extra = cohort.apply(attach_projections, axis=1, result_type="expand")
    cohort = pd.concat([cohort, extra], axis=1)
    cohort["tier"] = cohort["positionRank"].apply(
        lambda r: None if pd.isna(r) or r < 1 else int((r - 1) // 12 + 1)
    )
    cohort["sortPoints"] = (
        cohort["projectedPoints"]
        .fillna(cohort["fantasyPointsPerGame"].fillna(0) * 17)
        .map(lambda v: round1(float(v), 1))
    )

    # Same ordering as the exported global rank: value over replacement.
    inputs = [
        season_value_inputs(
            {
                "projectedFantasyPointsPerGame": row.get(
                    "projectedFantasyPointsPerGame"
                ),
                "projectedGames": row.get("projectedGames"),
            },
            row.get("fantasyPointsPerGame"),
        )
        for row in cohort.to_dict("records")
    ]
    levels = replacement_levels(
        [
            {"position": position, "full_season_points": full}
            for position, (full, _) in zip(cohort["position"], inputs, strict=True)
        ],
        key="full_season_points",
    )
    cohort["valueOverReplacement"] = [
        value_over_replacement(full, games, levels.get(position, 0.0))
        for position, (full, games) in zip(cohort["position"], inputs, strict=True)
    ]
    cohort = cohort.sort_values("valueOverReplacement", ascending=False).reset_index(
        drop=True
    )
    cohort["modelRank"] = range(1, len(cohort) + 1)

    if sleeper_index is not None and scores_artifact is not None:
        built = build_app_artifacts(
            scores_artifact, projections_artifact, season, sleeper_index
        )
        match_by_key = {
            (entry["playerName"], entry["position"]): entry
            for entry in built["match_report"]
        }
        rank_by_id = {r["playerId"]: r["rank"] for r in built["rankings"]}

        def sleeper_fields(row: pd.Series) -> pd.Series:
            entry = match_by_key.get((row["playerName"], row["position"]), {})
            player_id = entry.get("playerId")
            return pd.Series(
                {
                    "sleeperId": player_id,
                    "matchStatus": entry.get("status"),
                    "promoteRank": rank_by_id.get(player_id),
                }
            )

        cohort = pd.concat([cohort, cohort.apply(sleeper_fields, axis=1)], axis=1)
        cohort["modelRank"] = cohort["promoteRank"].fillna(cohort["modelRank"])

    return cohort


def lookup_players(cohort: pd.DataFrame, query: str) -> pd.DataFrame:
    q = query.lower().strip()
    mask = cohort["playerName"].str.lower().str.contains(q, na=False)
    cols = [
        "modelRank",
        "position",
        "positionRank",
        "tier",
        "playerName",
        "team",
        "productionScore",
        "fantasyPointsPerGame",
        "projectedPoints",
        "projectedFloor",
        "projectedCeiling",
        "sleeperId",
        "matchStatus",
    ]
    present = [c for c in cols if c in cohort.columns]
    sort_col = present[0] if present else "productionScore"
    return cohort.loc[mask].sort_values(sort_col)[present]
