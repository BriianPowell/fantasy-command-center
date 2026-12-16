import pandas as pd
import pytest

from fcc_model.projections import (
    ASSUMED_GAMES,
    MIN_OBSERVATIONS,
    build_point_projections_from_scores,
)
from fcc_model.transitions import build_transitions, collect_score_transition_pairs

SEASONS = ["2022", "2023", "2024", "2025"]


def _score_row(name: str, season: str, score: float, fppg: float, position="WR"):
    return {
        "playerName": name,
        "team": "XYZ",
        "position": position,
        "season": season,
        "qualified": True,
        "productionScore": score,
        "fantasyPointsPerGame": fppg,
    }


def _linear_scores(n_players: int, *, position="WR") -> pd.DataFrame:
    """Next-season FPPG is exactly 3 + 0.5 * this season's FPPG.

    `productionScore` is deliberately unrelated to FPPG: the fit must ignore it.
    """
    rows = []
    for i in range(n_players):
        name = f"{position}-{i}"
        fppg = 6.0 + 14.0 * i / max(n_players - 1, 1)
        junk_score = float((i * 37) % 100)
        for season in SEASONS:
            rows.append(_score_row(name, season, junk_score, fppg, position))
            fppg = 3.0 + 0.5 * fppg
    return pd.DataFrame(rows)


def test_build_transitions_pairs_consecutive_seasons():
    assert build_transitions(["2024", "2022", "2023"]) == ["2022->2023", "2023->2024"]


def test_transition_pairs_join_same_player_to_next_season():
    scores = pd.DataFrame(
        [
            _score_row("A", "2022", 50.0, 10.0),
            _score_row("A", "2023", 60.0, 12.0),
            _score_row("B", "2022", 40.0, 8.0),  # no 2023 row -> dropped
            _score_row("C", "2023", 70.0, 14.0),  # no 2022 row -> dropped
        ]
    )
    pairs = collect_score_transition_pairs(scores, "WR", ["2022", "2023"])
    assert pairs["playerName"].tolist() == ["A"]
    assert pairs["productionScore"].tolist() == [50.0]
    assert pairs["fppg"].tolist() == [10.0]
    assert pairs["fppgNext"].tolist() == [12.0]


def test_transition_pairs_ignore_unqualified_and_other_positions():
    scores = pd.DataFrame(
        [
            _score_row("A", "2022", 50.0, 10.0),
            {**_score_row("A", "2023", 60.0, 12.0), "qualified": False},
            _score_row("D", "2022", 50.0, 10.0, position="RB"),
            _score_row("D", "2023", 60.0, 12.0, position="RB"),
        ]
    )
    assert collect_score_transition_pairs(scores, "WR", ["2022", "2023"]).empty


def test_fit_recovers_line_and_is_trusted():
    artifact = build_point_projections_from_scores(_linear_scores(40), SEASONS)
    wr = artifact["positions"]["WR"]
    assert wr["fit"]["slope"] == pytest.approx(0.5, abs=1e-3)
    assert wr["fit"]["intercept"] == pytest.approx(3.0, abs=1e-3)
    assert wr["fit"]["r2"] == pytest.approx(1.0, abs=1e-3)
    assert wr["n"] >= MIN_OBSERVATIONS
    assert wr["trusted"] is True


def test_fit_uses_points_per_game_not_production_score():
    scores = _linear_scores(40)
    scrambled = scores.assign(
        productionScore=scores["productionScore"][::-1].to_numpy()
    )
    original = build_point_projections_from_scores(scores, SEASONS)
    other = build_point_projections_from_scores(scrambled, SEASONS)
    assert original["predictor"] == "fantasyPointsPerGame"
    for position in ("WR",):
        assert (
            original["positions"][position]["fit"]
            == other["positions"][position]["fit"]
        )
        rates = [
            row["projectedFantasyPointsPerGame"]
            for row in original["positions"][position]["projections"]
        ]
        assert rates == [
            row["projectedFantasyPointsPerGame"]
            for row in other["positions"][position]["projections"]
        ]


def test_cv_gate_beats_naive_baseline_on_majority_of_folds():
    validation = build_point_projections_from_scores(_linear_scores(40), SEASONS)[
        "positions"
    ]["WR"]["validation"]
    assert len(validation["folds"]) == len(SEASONS) - 1
    assert validation["cvImprovement"] > 0
    assert validation["foldsBeatingBaseline"] == len(validation["folds"])


def test_too_few_observations_is_untrusted():
    wr = build_point_projections_from_scores(_linear_scores(5), SEASONS)["positions"][
        "WR"
    ]
    assert wr["n"] < MIN_OBSERVATIONS
    assert wr["trusted"] is False


def test_noise_free_residuals_give_zero_width_band():
    wr = build_point_projections_from_scores(_linear_scores(40), SEASONS)["positions"][
        "WR"
    ]
    for row in wr["projections"]:
        assert row["projectedFloorPerGame"] == pytest.approx(
            row["projectedFantasyPointsPerGame"], abs=0.1
        )
        assert row["projectedCeilingPerGame"] == pytest.approx(
            row["projectedFantasyPointsPerGame"], abs=0.1
        )


def test_floor_below_ceiling_from_residual_quantiles():
    scores = _linear_scores(40)
    # Deterministic noise on the *next* season so residuals have real spread.
    noisy = scores.copy()
    noisy["fantasyPointsPerGame"] = [
        value + (-1.5 if i % 2 else 1.5)
        for i, value in enumerate(noisy["fantasyPointsPerGame"])
    ]
    wr = build_point_projections_from_scores(noisy, SEASONS)["positions"]["WR"]
    assert wr["band"]["floorZ"] < 0 < wr["band"]["ceilingZ"]
    for row in wr["projections"]:
        assert (
            row["projectedFloorPerGame"]
            <= row["projectedFantasyPointsPerGame"]
            <= row["projectedCeilingPerGame"]
        )


def test_projections_cover_latest_season_and_scale_by_assumed_games():
    wr = build_point_projections_from_scores(_linear_scores(40), SEASONS)["positions"][
        "WR"
    ]
    assert len(wr["projections"]) == 40
    rates = [row["projectedFantasyPointsPerGame"] for row in wr["projections"]]
    assert rates == sorted(rates, reverse=True)
    top = wr["projections"][0]
    assert top["projectedPoints"] == pytest.approx(
        top["projectedFantasyPointsPerGame"] * ASSUMED_GAMES, abs=0.1
    )


def test_unvalidated_positions_are_empty_but_present():
    artifact = build_point_projections_from_scores(_linear_scores(40), SEASONS)
    assert artifact["positions"]["QB"]["n"] == 0
    assert artifact["positions"]["QB"]["projections"] == []
    assert artifact["positions"]["QB"]["trusted"] is False


def _games_model(*, trusted: bool = True) -> dict:
    fit = {"intercept": 2.0, "slope": 12.0, "trusted": trusted}
    return {"positions": {"WR": fit}}


def test_games_model_scales_totals_by_expected_games_not_17():
    scores = _linear_scores(40).assign(games=17.0)

    wr = build_point_projections_from_scores(
        scores, SEASONS, games_model=_games_model()
    )["positions"]["WR"]

    top = wr["projections"][0]
    assert top["projectedGames"] == 14.0  # 2 + 12 * (17 / 17)
    assert top["projectedPoints"] == pytest.approx(
        top["projectedFantasyPointsPerGame"] * 14.0, abs=0.1
    )
    assert top["projectedFloor"] == pytest.approx(
        top["projectedFloorPerGame"] * 14.0, abs=0.1
    )


def test_games_model_uses_each_players_own_games_played():
    scores = _linear_scores(40)
    scores["games"] = [
        17.0 if row.playerName.endswith("-39") else 8.5 for row in scores.itertuples()
    ]

    wr = build_point_projections_from_scores(
        scores, SEASONS, games_model=_games_model()
    )["positions"]["WR"]
    games = {row["playerName"]: row["projectedGames"] for row in wr["projections"]}

    assert games["WR-39"] == 14.0
    assert games["WR-0"] == 8.0  # 2 + 12 * 0.5


def test_untrusted_or_missing_games_model_keeps_the_flat_17():
    scores = _linear_scores(40).assign(games=17.0)

    for model in (None, _games_model(trusted=False)):
        wr = build_point_projections_from_scores(scores, SEASONS, games_model=model)[
            "positions"
        ]["WR"]
        assert {row["projectedGames"] for row in wr["projections"]} == {17.0}
