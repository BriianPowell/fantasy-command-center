from fcc_model.promote import (
    build_app_artifacts,
    dedupe_ranking_rows_by_player_id,
    replacement_levels,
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


def _pool(position, points):
    return [{"position": position, "sort_points": value} for value in points]


def test_replacement_levels_use_first_non_starter_with_flex_to_deepest():
    rows = (
        _pool("QB", [400, 300, 200])
        + _pool("RB", [300, 280, 260, 240, 220])
        + _pool("WR", [290, 270, 250, 230])
    )
    levels = replacement_levels(
        rows, teams=1, starters={"QB": 1, "RB": 2, "WR": 2}, flex_slots=1
    )

    # RB 260 is the best leftover flex candidate, so RB starters become three.
    assert levels == {"QB": 300, "RB": 240, "WR": 250}


def test_replacement_levels_fall_back_to_weakest_when_pool_is_short():
    levels = replacement_levels(
        _pool("QB", [300, 250]), teams=12, starters={"QB": 1}, flex_slots=0
    )
    assert levels == {"QB": 250}


def test_global_rank_is_value_over_replacement_not_raw_points():
    qbs = [
        {"position": "QB", "sort_points": value, "player_id": f"q{i}"}
        for i, value in enumerate([380, 370, 360, 350, 340, 330], start=1)
    ]
    rbs = [
        {"position": "RB", "sort_points": value, "player_id": f"r{i}"}
        for i, value in enumerate([300, 280, 200, 190, 180, 170], start=1)
    ]
    levels = replacement_levels(
        qbs + rbs, teams=2, starters={"QB": 1, "RB": 2}, flex_slots=0
    )
    best_qb = qbs[0]["sort_points"] - levels["QB"]
    best_rb = rbs[0]["sort_points"] - levels["RB"]

    assert qbs[0]["sort_points"] > rbs[0]["sort_points"]
    assert best_rb > best_qb


def test_value_over_replacement_fills_missed_games_with_replacement():
    from fcc_model.promote import season_value_inputs, value_over_replacement

    # 20 ppg player against a 15 ppg replacement (255 over 17 games).
    full, games = season_value_inputs(
        {"projectedFantasyPointsPerGame": 20.0, "projectedGames": 8.5}, None
    )
    assert (full, games) == (340.0, 8.5)
    # Half the games: half the edge, not 340/2 - 255 below replacement.
    assert value_over_replacement(full, games, 255.0) == 42.5
    assert value_over_replacement(full, 17.0, 255.0) == 85.0


def test_season_value_inputs_treat_missing_projection_as_full_season():
    from fcc_model.promote import season_value_inputs

    assert season_value_inputs(None, 10.0) == (170.0, 17.0)
    assert season_value_inputs(
        {"projectedFantasyPointsPerGame": 10.0, "projectedGames": float("nan")}, None
    ) == (170.0, 17.0)
    assert season_value_inputs(None, None) == (0.0, 17.0)


def test_injury_prone_star_outranks_a_replacement_level_full_timer():
    from fcc_model.promote import value_over_replacement

    level = 200.0
    star = value_over_replacement(340.0, 8.0, level)
    filler = value_over_replacement(210.0, 17.0, level)
    assert star > filler
