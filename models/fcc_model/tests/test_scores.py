from fcc_model.scores import build_production_scores
from fcc_model.specs import SCORED_POSITIONS


def wr(player_name, *, games=17, per_game, target_share=20.0, season="2025"):
    points, yards, catches, touchdowns = per_game
    return {
        "playerName": player_name,
        "position": "WR",
        "season": season,
        "team": "AAA",
        "games": games,
        "fantasyPoints": points * games,
        "fantasyPointsPerGame": points,
        "receivingYards": yards * games,
        "receptions": catches * games,
        "receivingTouchdowns": touchdowns * games,
        "targetShare": target_share,
    }


COHORT = [
    wr("Best", per_game=(20, 100, 7, 0.7), target_share=28),
    wr("Middle", per_game=(12, 60, 4.5, 0.35), target_share=20),
    wr("Worst", per_game=(5, 25, 2, 0.06), target_share=12),
]


def test_build_production_scores_ranks_cohort():
    scores = {s["playerName"]: s for s in build_production_scores(COHORT)}
    assert scores["Best"]["productionScore"] == 100
    assert scores["Best"]["positionRank"] == 1
    assert scores["Worst"]["productionScore"] == 0
    assert scores["Worst"]["positionRank"] == 3


def test_scored_positions_match_app():
    assert sorted(SCORED_POSITIONS) == ["DEF", "K", "QB", "RB", "TE", "WR"]


def test_short_season_unqualified():
    cameo = wr("Cameo", games=3, per_game=(40, 200, 12, 2))
    scores = {s["playerName"]: s for s in build_production_scores([*COHORT, cameo])}
    assert scores["Cameo"]["qualified"] is False
    assert scores["Cameo"]["productionScore"] is None
