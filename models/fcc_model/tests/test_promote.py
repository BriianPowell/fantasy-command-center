from fcc_model.promote import (
    build_app_artifacts,
    dedupe_ranking_rows_by_player_id,
)
from fcc_model.sleeper import index_sleeper_players


def _sleeper_index():
    return index_sleeper_players(
        {
            "p1": {
                "player_id": "99",
                "full_name": "Alpha Back",
                "position": "RB",
                "team": "AAA",
                "active": True,
                "search_rank": 1,
            },
            "p2": {
                "player_id": "88",
                "full_name": "Beta Back",
                "position": "RB",
                "team": "BBB",
                "active": True,
                "search_rank": 2,
            },
        }
    )


def test_build_app_artifacts_ranks_by_projected_points():
    built = build_app_artifacts(
        scores_artifact={
            "scores": [
                {
                    "season": "2025",
                    "playerName": "Alpha Back",
                    "position": "RB",
                    "team": "AAA",
                    "qualified": True,
                    "positionRank": 1,
                    "productionScore": 95,
                    "fantasyPointsPerGame": 18,
                },
                {
                    "season": "2025",
                    "playerName": "Beta Back",
                    "position": "RB",
                    "team": "BBB",
                    "qualified": True,
                    "positionRank": 2,
                    "productionScore": 90,
                    "fantasyPointsPerGame": 16,
                },
            ]
        },
        projections_artifact={
            "positions": {
                "RB": {
                    "projections": [
                        {
                            "playerName": "Alpha Back",
                            "projectedPoints": 300,
                            "projectedFloor": 250,
                            "projectedCeiling": 340,
                        },
                        {
                            "playerName": "Beta Back",
                            "projectedPoints": 250,
                            "projectedFloor": 200,
                            "projectedCeiling": 290,
                        },
                    ]
                }
            }
        },
        season="2025",
        sleeper_index=_sleeper_index(),
    )

    assert all(r["status"] == "matched" for r in built["match_report"])
    assert built["rankings"][0]["playerId"] == "99"
    assert built["rankings"][0]["rank"] == 1
    assert built["projections"][0]["projectedPoints"] == 300


def test_dedupe_ranking_rows_keeps_stronger_signal():
    rows = dedupe_ranking_rows_by_player_id(
        [
            {
                "player_id": "1",
                "sort_points": 100,
                "production_score": 50,
                "position_rank": 2,
            },
            {
                "player_id": "1",
                "sort_points": 200,
                "production_score": 60,
                "position_rank": 1,
            },
        ]
    )
    assert len(rows) == 1
    assert rows[0]["sort_points"] == 200
