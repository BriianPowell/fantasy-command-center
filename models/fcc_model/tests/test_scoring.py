from fcc_model.scores import build_production_scores
from fcc_model.scoring import PPR_RULES, STANDARD_RULES


def _by_name(rows):
    return {r["playerName"]: r for r in rows}


def test_ppr_splits_backfield_with_same_standard_fpts():
    receiver = {
        "playerName": "Receiver Back",
        "position": "RB",
        "season": "2025",
        "team": "AAA",
        "games": 16,
        "fantasyPoints": 120,
        "fantasyPointsPerGame": 7.5,
        "rushingYards": 500,
        "rushingTouchdowns": 4,
        "receptions": 80,
        "receivingYards": 400,
        "receivingTouchdowns": 1,
        "fumblesLost": 0,
    }
    grinder = {
        "playerName": "Grinder Back",
        "position": "RB",
        "season": "2025",
        "team": "BBB",
        "games": 16,
        "fantasyPoints": 120,
        "fantasyPointsPerGame": 7.5,
        "rushingYards": 1200,
        "rushingTouchdowns": 0,
        "receptions": 0,
        "receivingYards": 0,
        "receivingTouchdowns": 0,
        "fumblesLost": 0,
    }
    standard = _by_name(
        build_production_scores([receiver, grinder], scoring_rules=STANDARD_RULES)
    )
    assert abs(standard["Receiver Back"]["fantasyPoints"] - 120) < 0.05
    ppr = _by_name(
        build_production_scores([receiver, grinder], scoring_rules=PPR_RULES)
    )
    assert ppr["Receiver Back"]["fantasyPoints"] > ppr["Grinder Back"]["fantasyPoints"]
    assert (
        ppr["Receiver Back"]["productionScore"] > ppr["Grinder Back"]["productionScore"]
    )


def test_kicker_unchanged_under_ppr_rules():
    kicker = {
        "playerName": "Reliable Kicker",
        "position": "K",
        "season": "2025",
        "team": "AAA",
        "games": 16,
        "fantasyPoints": 150,
        "fantasyPointsPerGame": 9.375,
        "stats": {"fieldGoalsMade": 30, "fieldGoals50plus": 3},
    }
    before = build_production_scores([kicker], scoring_rules=STANDARD_RULES)[0]
    after = build_production_scores([kicker], scoring_rules=PPR_RULES)[0]
    assert after["fantasyPoints"] == before["fantasyPoints"]
