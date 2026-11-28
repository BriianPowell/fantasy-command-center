import pandas as pd

from fcc_model.weights import (
    build_production_weights,
    collect_metric_transition_pairs,
)


def test_collect_transition_pairs_joins_by_name():
    players = pd.DataFrame(
        [
            {
                "season": "2021",
                "position": "RB",
                "playerName": "A",
                "games": 16,
                "fantasyPointsPerGame": 10.0,
                "rushingYards": 800,
                "rushingTouchdowns": 6,
                "receivingTouchdowns": 0,
                "receptions": 20,
                "receivingYards": 150,
            },
            {
                "season": "2022",
                "position": "RB",
                "playerName": "A",
                "games": 16,
                "fantasyPointsPerGame": 15.0,
                "rushingYards": 960,
                "rushingTouchdowns": 8,
                "receivingTouchdowns": 1,
                "receptions": 25,
                "receivingYards": 200,
            },
        ]
    )
    pairs = collect_metric_transition_pairs(players, "RB", ["2021", "2022"])
    assert len(pairs) == 1
    assert pairs[0]["fppgN"] == 10.0
    assert pairs[0]["fppgNext"] == 15.0


def test_build_production_weights_returns_anchor_weight():
    players = pd.DataFrame(
        [
            {
                "season": "2021",
                "position": "WR",
                "playerName": f"P{i}",
                "games": 16,
                "fantasyPointsPerGame": 10 + i,
                "receivingYards": 900 + i * 10,
                "receptions": 70 + i,
                "receivingTouchdowns": 5,
                "targetShare": 0.2,
            }
            for i in range(35)
        ]
        + [
            {
                "season": "2022",
                "position": "WR",
                "playerName": f"P{i}",
                "games": 16,
                "fantasyPointsPerGame": 11 + i,
                "receivingYards": 910 + i * 10,
                "receptions": 72 + i,
                "receivingTouchdowns": 5,
                "targetShare": 0.21,
            }
            for i in range(35)
        ]
    )
    result = build_production_weights(players, ["2021", "2022"])
    weights = result["WR"]["weights"]
    assert abs(sum(weights.values()) - 1.0) < 1e-6
    assert weights["fantasyPointsPerGame"] > 0.9
