"""Point projection calibration.

The fit regresses next-season fantasy points per game on this season's fantasy
points per game. It deliberately does not use `productionScore`: that score is
rank-scaled (it correlates only ~0.92-0.95 with points per game), and fitting on it
lost to plain persistence at RB/WR/TE (see `experiments/history_experiment.py`).
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from .bands import (
    CEILING_QUANTILE,
    FLOOR_QUANTILE,
    MIN_OBSERVATIONS,
    Band,
    fit_band,
    held_out_coverage,
    out_of_sample_residuals,
)
from .games_model import FULL_SEASON, expected_games, season_length
from .stats import (
    linear_regression,
    mean,
    mean_absolute_error,
    round1,
)
from .transitions import build_transitions, collect_score_transition_pairs

ASSUMED_GAMES = 17
VALIDATED_POSITIONS = ["QB", "RB", "WR", "TE"]
PREDICTOR = "fantasyPointsPerGame"
ZERO_BAND_SPEC = {
    "spreadScale": 0.0,
    "spreadExponent": 0.0,
    "floorZ": 0.0,
    "ceilingZ": 0.0,
}


def _analyze_position(
    scores: pd.DataFrame, position: str, seasons: list[str]
) -> dict[str, Any]:
    pairs = collect_score_transition_pairs(scores, position, seasons)
    transitions = build_transitions(seasons)

    if pairs.empty:
        empty_fit = {"intercept": 0.0, "slope": 0.0, "r": 0.0, "r2": 0.0}
        return {
            "n": 0,
            "fit": empty_fit,
            "validation": {
                "cvImprovement": 0.0,
                "folds": [],
                "foldsBeatingBaseline": 0,
            },
            "band": dict(ZERO_BAND_SPEC),
            "bandCoverage": None,
            "trusted": False,
        }

    xs = pairs["fppg"].tolist()
    ys = pairs["fppgNext"].tolist()
    overall = linear_regression(xs, ys)

    folds: list[dict[str, Any]] = []

    for test_transition in transitions:
        train = pairs[pairs["transition"] != test_transition]
        test = pairs[pairs["transition"] == test_transition]
        if len(train) < MIN_OBSERVATIONS or test.empty:
            continue

        fit = linear_regression(
            train["fppg"].tolist(),
            train["fppgNext"].tolist(),
        )
        naive = mean(train["fppgNext"].tolist())

        actual = test["fppgNext"].tolist()
        predicted = [
            fit.intercept + fit.slope * score for score in test["fppg"].tolist()
        ]
        baseline_predicted = [naive] * len(actual)

        mae = mean_absolute_error(actual, predicted)
        baseline_mae = mean_absolute_error(actual, baseline_predicted)
        improvement = (
            0.0 if baseline_mae == 0 else ((baseline_mae - mae) / baseline_mae) * 100
        )
        folds.append(
            {
                "testTransition": test_transition,
                "n": len(test),
                "mae": round1(mae, 2),
                "baselineMae": round1(baseline_mae, 2),
                "improvement": round1(improvement, 1),
            }
        )

    cv_improvement = round1(mean([f["improvement"] for f in folds]), 1)
    folds_beating = sum(1 for f in folds if f["improvement"] > 0)
    trusted = (
        len(pairs) >= MIN_OBSERVATIONS
        and cv_improvement > 0
        and folds_beating > len(folds) / 2
    )

    residuals = out_of_sample_residuals(pairs)
    band_spec = dict(ZERO_BAND_SPEC)
    if not residuals.empty:
        band = fit_band(residuals["pred"], residuals["resid"])
        band_spec = {
            "spreadScale": round1(band.spread_scale, 6),
            "spreadExponent": round1(band.spread_exponent, 4),
            "floorZ": round1(band.floor_z, 3),
            "ceilingZ": round1(band.ceiling_z, 3),
        }

    return {
        "n": len(pairs),
        "fit": {
            "intercept": round1(overall.intercept, 3),
            "slope": round1(overall.slope, 3),
            "r": round1(overall.r, 3),
            "r2": round1(overall.r2, 3),
        },
        "validation": {
            "cvImprovement": cv_improvement,
            "folds": folds,
            "foldsBeatingBaseline": folds_beating,
        },
        "band": band_spec,
        "bandCoverage": held_out_coverage(pairs),
        "trusted": trusted,
    }


def _project_latest_season(
    scores: pd.DataFrame,
    position: str,
    seasons: list[str],
    analysis: dict[str, Any],
    games_model: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    latest = seasons[-1]
    games_fit = ((games_model or {}).get("positions") or {}).get(position)
    if games_fit is not None and not games_fit.get("trusted"):
        games_fit = None
    fit = analysis["fit"]
    spec = analysis["band"]
    band = Band(
        spread_scale=spec["spreadScale"],
        spread_exponent=spec["spreadExponent"],
        floor_z=spec["floorZ"],
        ceiling_z=spec["ceilingZ"],
    )
    candidates = scores[
        (scores["season"] == latest)
        & (scores["position"] == position)
        & (scores["qualified"].astype(bool))
    ]

    projections: list[dict[str, Any]] = []
    for _, player in candidates.iterrows():
        rate = max(
            0.0,
            round1(fit["intercept"] + fit["slope"] * player[PREDICTOR], 1),
        )
        floor_rate = max(0.0, round1(float(band.floor(rate)), 1))
        ceiling_rate = max(0.0, round1(float(band.ceiling(rate)), 1))
        if games_fit is None:
            games = float(ASSUMED_GAMES)
        else:
            games = round1(
                expected_games(
                    games_fit["intercept"],
                    games_fit["slope"],
                    float(player["games"]) / season_length(int(latest)),
                ),
                1,
            )
        projections.append(
            {
                "playerName": player["playerName"],
                "team": player["team"],
                "productionScore": player["productionScore"],
                "projectedFantasyPointsPerGame": rate,
                "projectedFloorPerGame": floor_rate,
                "projectedCeilingPerGame": ceiling_rate,
                "projectedGames": games,
                "projectedPoints": round1(rate * games, 1),
                "projectedFloor": round1(floor_rate * games, 1),
                "projectedCeiling": round1(ceiling_rate * games, 1),
            }
        )

    projections.sort(key=lambda row: row["projectedFantasyPointsPerGame"], reverse=True)
    return projections


def build_point_projections_from_scores(
    scores: pd.DataFrame,
    seasons: list[str],
    *,
    generated_at: str | None = None,
    games_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the same artifact shape as data:projections.

    With a `games_model` (see `games_model.py`), totals use each player's expected
    games; without one every player is assumed to play `ASSUMED_GAMES`.
    """
    positions: dict[str, Any] = {}
    for position in VALIDATED_POSITIONS:
        analysis = _analyze_position(scores, position, seasons)
        positions[position] = {
            **analysis,
            "projections": _project_latest_season(
                scores, position, seasons, analysis, games_model
            ),
        }

    return {
        "generatedAt": generated_at,
        "seasons": seasons,
        "minObservations": MIN_OBSERVATIONS,
        "floorQuantile": FLOOR_QUANTILE,
        "ceilingQuantile": CEILING_QUANTILE,
        "assumedGames": ASSUMED_GAMES if games_model is None else FULL_SEASON,
        "gamesModel": games_model is not None,
        "predictor": PREDICTOR,
        "source": "fcc_model (python)",
        "positions": positions,
    }


def compare_fit_to_artifact(
    recompute: dict, artifact: dict, position: str
) -> pd.DataFrame:
    """Side-by-side fit stats (recompute vs on-disk artifact) for notebook gates."""
    py = recompute["positions"][position]["fit"]
    saved = artifact["positions"][position]["fit"]
    return pd.DataFrame(
        [
            {
                "field": k,
                "recompute": py[k],
                "artifact": saved[k],
                "delta": round(py[k] - saved[k], 4),
            }
            for k in ("intercept", "slope", "r", "r2")
        ]
    )
