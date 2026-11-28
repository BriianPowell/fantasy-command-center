"""Correlation fits + weights (ported from build-correlations.test.mjs)."""

from fcc_model.correlations import build_correlations

SEASONS = ["2021", "2022", "2023", "2024", "2025"]
TEAMS = 32
MIN_GAMES = 8


def synthetic_production_scores(players):
    return [
        {
            "playerName": player["playerName"],
            "position": player["position"],
            "season": player["season"],
            "team": player["team"],
            "games": player["games"],
            "fantasyPoints": player["fantasyPoints"],
            "fantasyPointsPerGame": player["fantasyPointsPerGame"],
            "qualified": player["games"] >= MIN_GAMES,
            "productionScore": min(
                99, max(1, (player["fantasyPointsPerGame"] - 8) * 9)
            ),
        }
        for player in players
    ]


def scramble(index, seed):
    return (index * 17 + seed * 7) % TEAMS


def make_league(*, coupled=True):
    players = []
    advanced = []
    for season_index, season in enumerate(SEASONS):
        for i in range(TEAMS):
            team = f"T{i:02d}"
            quality = i if coupled else scramble(i, season_index)
            advanced.append(
                {
                    "season": season,
                    "position": "QB",
                    "team": team,
                    "passAttempts": 500,
                    "sacksTaken": 30,
                    "knockdowns": 75 - 2 * i,
                    "hurries": 75 - 2 * i,
                    "pocketTime": 2.5,
                }
            )
            advanced.append(
                {
                    "season": season,
                    "position": "RB",
                    "team": team,
                    "rushAttempts": 400,
                    "yardsBeforeContact": 400 + 20 * i,
                    "yardsAfterContact": 400,
                }
            )
            players.append(
                {
                    "playerName": f"QB {team}",
                    "position": "QB",
                    "season": season,
                    "team": team,
                    "games": 17,
                    "fantasyPoints": (10 + quality) * 17,
                    "fantasyPointsPerGame": 10 + quality,
                }
            )
    scores = synthetic_production_scores(players)
    return {
        "seasons": SEASONS,
        "players": players,
        "advanced": advanced,
        "scores": scores,
    }


def test_recovers_trusted_line_to_qb_relationship():
    result = build_correlations(
        seasons=SEASONS,
        advanced=make_league()["advanced"],
        imported_at="X",
        scores=make_league()["scores"],
    )
    oline = result["relationships"]["olineToQb"]
    assert oline["r"] > 0.7
    assert oline["trusted"] is True
    assert oline["validation"]["foldsBeatingBaseline"] == len(SEASONS)
    assert result["weights"]["QB"]["offensiveLine"] > 0.5


def test_refuses_weight_when_relationship_does_not_generalise():
    league = make_league(coupled=False)
    result = build_correlations(
        seasons=SEASONS,
        advanced=league["advanced"],
        imported_at="X",
        scores=league["scores"],
    )
    assert result["relationships"]["olineToQb"]["trusted"] is False
    assert result["weights"]["QB"]["offensiveLine"] == 0
    assert result["weights"]["QB"]["historicalProduction"] == 1


def test_position_weights_sum_to_one():
    league = make_league()
    result = build_correlations(
        seasons=SEASONS,
        advanced=league["advanced"],
        imported_at="X",
        scores=league["scores"],
    )
    for position, position_weights in result["weights"].items():
        total = sum(position_weights.values())
        assert abs(total - 1) < 1e-6, position


def test_cross_validates_every_season():
    league = make_league()
    result = build_correlations(
        seasons=SEASONS,
        advanced=league["advanced"],
        imported_at="X",
        scores=league["scores"],
    )
    validation = result["relationships"]["olineToQb"]["validation"]
    assert [f["testSeason"] for f in validation["folds"]] == SEASONS
    assert validation["folds"][0]["trainSeasons"] == SEASONS[1:]
    assert validation["latestSeason"]["testSeason"] == "2025"


def test_line_effect_bounds_documented():
    league = make_league()
    result = build_correlations(
        seasons=SEASONS,
        advanced=league["advanced"],
        imported_at="X",
        scores=league["scores"],
    )
    rel = result["relationships"]
    assert "upper bound" in rel["passProtectionToQb"]["caveat"]
    assert "lower bound" in rel["runBlockingToQb"]["caveat"]


def test_qb_to_wr_survives_no_data():
    league = make_league()
    result = build_correlations(
        seasons=SEASONS,
        advanced=league["advanced"],
        imported_at="X",
        scores=league["scores"],
    )
    assert result["relationships"]["qbToLeadWr"]["n"] == 0
    assert result["relationships"]["qbToLeadWr"]["trusted"] is False
    assert result["weights"]["WR"]["historicalProduction"] == 1
