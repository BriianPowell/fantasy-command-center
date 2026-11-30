"""The explorer cohort must order players the way the exported rank does."""

from __future__ import annotations

import pandas as pd

from fcc_model.cohort import build_model_cohort


def _scores() -> pd.DataFrame:
    rows = []
    for position, points in (
        ("QB", [25.0, 24.0, 23.0]),
        ("RB", [20.0, 19.0, 10.0]),
    ):
        for index, ppg in enumerate(points):
            rows.append(
                {
                    "playerName": f"{position}{index}",
                    "team": "XYZ",
                    "position": position,
                    "season": "2025",
                    "qualified": True,
                    "productionScore": 50.0,
                    "positionRank": index + 1,
                    "fantasyPointsPerGame": ppg,
                }
            )
    return pd.DataFrame(rows)


def _projections(scores: pd.DataFrame) -> dict:
    positions: dict = {}
    for row in scores.to_dict("records"):
        block = positions.setdefault(row["position"], {"projections": []})
        block["projections"].append(
            {
                "playerName": row["playerName"],
                "projectedFantasyPointsPerGame": row["fantasyPointsPerGame"],
                "projectedPoints": row["fantasyPointsPerGame"] * 17,
                "projectedFloor": 0.0,
                "projectedCeiling": 0.0,
            }
        )
    return {"positions": positions}


def test_model_rank_is_value_over_replacement_not_raw_points():
    scores = _scores()
    cohort = build_model_cohort(scores, _projections(scores), "2025")

    assert cohort["sortPoints"].max() > cohort.iloc[0]["sortPoints"]
    assert cohort.iloc[0]["playerName"] == "RB0"
    assert list(cohort["modelRank"]) == list(range(1, len(cohort) + 1))
    assert cohort["valueOverReplacement"].is_monotonic_decreasing
