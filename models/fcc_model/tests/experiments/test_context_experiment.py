"""The context experiment must detect a planted effect and reject pure noise."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fcc_model.experiments.context_experiment import (
    ContextSpec,
    build_context_pairs,
    context_lookups,
    evaluate_spec,
    lead_qb_scores,
)

SEASONS = ["2021", "2022", "2023", "2024", "2025"]
TEAMS = [f"T{i:02d}" for i in range(32)]


def _synthetic(effect: float, seed: int = 7):
    """QB rows whose next-season output depends on last season's line (`effect`)."""
    rng = np.random.default_rng(seed)
    oline = {
        (team, season): float(rng.normal()) for team in TEAMS for season in SEASONS
    }
    rows = []
    prod = {(team, k): float(rng.normal(20, 3)) for team in TEAMS for k in range(4)}
    for i, season in enumerate(SEASONS):
        if i:
            prev = SEASONS[i - 1]
            prod = {
                (team, k): 0.5 * prod[(team, k)]
                + 8
                + effect * oline[(team, prev)]
                + float(rng.normal(0, 1))
                for team in TEAMS
                for k in range(4)
            }
        for (team, k), value in prod.items():
            rows.append(
                {
                    "playerName": f"{team}-{k}",
                    "team": team,
                    "position": "QB",
                    "season": season,
                    "fantasyPoints": value * 17,
                    "fantasyPointsPerGame": value,
                    "productionScore": value,
                    "qualified": True,
                }
            )
    profiles = [
        {"team": t, "season": s, "passProtectionScore": v}
        for (t, s), v in oline.items()
    ]
    return pd.DataFrame(rows), profiles


SPEC = ContextSpec("QB", ("pass_protection",), "prior")


def test_planted_context_effect_is_detected():
    scores, oline = _synthetic(effect=3.0)
    lookups = context_lookups(scores, oline, [])
    result = evaluate_spec(scores, SEASONS, SPEC, lookups)
    assert result["helps"] is True
    assert result["gain_ci_low"] > 0
    assert result["folds_context_wins"] == 4


def test_pure_noise_context_is_rejected():
    scores, oline = _synthetic(effect=0.0)
    lookups = context_lookups(scores, oline, [])
    result = evaluate_spec(scores, SEASONS, SPEC, lookups)
    assert result["helps"] is False


def test_lead_qb_is_the_highest_scoring_qualified_qb():
    scores = pd.DataFrame(
        [
            ("A", "X", 300.0, 61.0, True),
            ("B", "X", 200.0, 99.0, True),
            ("C", "X", 999.0, 10.0, False),
        ],
        columns=[
            "playerName",
            "team",
            "fantasyPoints",
            "productionScore",
            "qualified",
        ],
    ).assign(position="QB", season="2025")
    assert lead_qb_scores(scores) == {("X", "2025"): 61.0}


def test_next_basis_uses_the_new_team_and_incomplete_context_is_dropped():
    scores = pd.DataFrame(
        [
            ("P", "AAA", "2024", 10.0, 10.0),
            ("P", "BBB", "2025", 12.0, 12.0),
            ("Q", "AAA", "2024", 8.0, 8.0),
            ("Q", "AAA", "2025", 9.0, 9.0),
        ],
        columns=[
            "playerName",
            "team",
            "season",
            "fantasyPointsPerGame",
            "productionScore",
        ],
    ).assign(position="QB", qualified=True, fantasyPoints=100.0)
    lookups = {"pass_protection": {("BBB", "2024"): 70.0}}  # AAA has no line data
    spec = ContextSpec("QB", ("pass_protection",), "next")
    pairs = build_context_pairs(scores, ["2024", "2025"], spec, lookups)
    assert pairs["playerName"].tolist() == ["P"]
    assert pairs["pass_protection"].tolist() == [70.0]
    assert pairs["fppgNext"].tolist() == [12.0]
