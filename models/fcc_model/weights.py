"""Production weight validation."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .specs import ANCHOR_METRIC, POSITION_SPECS, VALIDATED_POSITIONS
from .stats import linear_regression, mean, mean_absolute_error, round1
from .transitions import build_transitions

MIN_OBSERVATIONS = 30


def _row_dict(row: pd.Series) -> dict[str, Any]:
    return row.to_dict()


def collect_metric_transition_pairs(
    players: pd.DataFrame, position: str, seasons: list[str]
) -> list[dict[str, Any]]:
    spec = POSITION_SPECS[position]
    min_games = spec["minGames"]
    metric_names = [n for n in spec["metrics"] if n != ANCHOR_METRIC]
    pairs: list[dict[str, Any]] = []

    for transition in build_transitions(seasons):
        from_season, to_season = transition.split("->")
        season_a = players[
            (players["season"] == from_season)
            & (players["position"] == position)
            & (players["games"] >= min_games)
        ]
        season_b = players[
            (players["season"] == to_season)
            & (players["position"] == position)
            & (players["games"] >= min_games)
        ]
        next_by_name = season_b.set_index("playerName", drop=False)

        for _, player_a in season_a.iterrows():
            name = player_a["playerName"]
            if name not in next_by_name.index:
                continue
            player_b = next_by_name.loc[name]
            if isinstance(player_b, pd.DataFrame):
                player_b = player_b.iloc[0]
            row_a = _row_dict(player_a)
            row_b = _row_dict(player_b)
            pairs.append(
                {
                    "transition": transition,
                    "playerName": name,
                    "fppgN": spec["metrics"][ANCHOR_METRIC]["value"](row_a),
                    "fppgNext": spec["metrics"][ANCHOR_METRIC]["value"](row_b),
                    "metrics": {
                        name: spec["metrics"][name]["value"](row_a)
                        for name in metric_names
                    },
                }
            )
    return pairs


def _fit_baseline(pairs: list[dict[str, Any]]):
    return linear_regression(
        [p["fppgN"] for p in pairs],
        [p["fppgNext"] for p in pairs],
    )


def _residuals(pairs: list[dict[str, Any]], baseline) -> list[float]:
    return [
        p["fppgNext"] - (baseline.intercept + baseline.slope * p["fppgN"])
        for p in pairs
    ]


def _analyze_metric(
    pairs: list[dict[str, Any]], metric_name: str, transitions: list[str]
) -> dict[str, Any]:
    baseline_overall = _fit_baseline(pairs)
    residual_fit = linear_regression(
        [p["metrics"][metric_name] for p in pairs],
        _residuals(pairs, baseline_overall),
    )
    total_share = residual_fit.r2 * (1 - baseline_overall.r2)

    folds: list[dict[str, Any]] = []
    for test_transition in transitions:
        train = [p for p in pairs if p["transition"] != test_transition]
        test = [p for p in pairs if p["transition"] == test_transition]
        if len(train) < MIN_OBSERVATIONS or not test:
            continue

        base_fit = _fit_baseline(train)
        train_residuals = _residuals(train, base_fit)
        resid_fit = linear_regression(
            [p["metrics"][metric_name] for p in train],
            train_residuals,
        )

        actual = [p["fppgNext"] for p in test]
        base_predicted = [
            base_fit.intercept + base_fit.slope * p["fppgN"] for p in test
        ]
        combined_predicted = [
            base_predicted[i]
            + resid_fit.intercept
            + resid_fit.slope * test[i]["metrics"][metric_name]
            for i in range(len(test))
        ]

        baseline_mae = mean_absolute_error(actual, base_predicted)
        combined_mae = mean_absolute_error(actual, combined_predicted)
        improvement = (
            0.0
            if baseline_mae == 0
            else ((baseline_mae - combined_mae) / baseline_mae) * 100
        )
        folds.append(
            {
                "testTransition": test_transition,
                "n": len(test),
                "mae": round1(combined_mae, 2),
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

    return {
        "n": len(pairs),
        "r": round(residual_fit.r, 3),
        "r2": round(residual_fit.r2, 3),
        "totalShare": round(max(total_share, 0), 3),
        "validation": {
            "cvImprovement": cv_improvement,
            "folds": folds,
            "foldsBeatingBaseline": folds_beating,
        },
        "trusted": trusted,
    }


def _derive_weights(metrics: dict[str, dict[str, Any]]) -> dict[str, float]:
    weights = {ANCHOR_METRIC: 1.0}
    for name, result in metrics.items():
        share = result["totalShare"] if result["trusted"] else 0.0
        weights[name] = round(share, 3)
        weights[ANCHOR_METRIC] -= share
    weights[ANCHOR_METRIC] = round(max(weights[ANCHOR_METRIC], 0.0), 3)
    return weights


def build_production_weights(
    players: pd.DataFrame, seasons: list[str]
) -> dict[str, Any]:
    positions: dict[str, Any] = {}
    for position in VALIDATED_POSITIONS:
        spec = POSITION_SPECS[position]
        pairs = collect_metric_transition_pairs(players, position, seasons)
        transitions = build_transitions(seasons)
        metric_names = [n for n in spec["metrics"] if n != ANCHOR_METRIC]
        metrics = {
            name: _analyze_metric(pairs, name, transitions) for name in metric_names
        }
        positions[position] = {
            "n": len(pairs),
            "metrics": metrics,
            "weights": _derive_weights(metrics),
            "currentWeights": {
                name: metric["weight"] for name, metric in spec["metrics"].items()
            },
        }
    return positions


def build_production_weights_artifact(
    players: pd.DataFrame,
    seasons: list[str],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    return {
        "generatedAt": generated_at,
        "seasons": seasons,
        "minObservations": MIN_OBSERVATIONS,
        "positions": build_production_weights(players, seasons),
    }


def compare_weights_to_artifact(
    recompute: dict[str, Any], artifact: dict[str, Any], position: str
) -> pd.DataFrame:
    py = recompute["positions"][position]["weights"]
    saved = artifact["positions"][position]["weights"]
    names = sorted(set(py) | set(saved))
    return pd.DataFrame(
        [
            {
                "metric": name,
                "recompute": py.get(name),
                "artifact": saved.get(name),
                "delta": round((py.get(name) or 0) - (saved.get(name) or 0), 4),
            }
            for name in names
        ]
    )


def weight_validation_table(validation_blob: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for pos, block in (validation_blob.get("positions") or {}).items():
        for metric, detail in (block.get("metrics") or {}).items():
            rows.append(
                {
                    "position": pos,
                    "metric": metric,
                    "trusted": detail.get("trusted"),
                    "totalShare": detail.get("totalShare"),
                    "cvImprovement": (detail.get("validation") or {}).get(
                        "cvImprovement"
                    ),
                    "validatedWeight": (block.get("weights") or {}).get(metric),
                    "shippedWeight": (block.get("currentWeights") or {}).get(metric),
                }
            )
    return pd.DataFrame(rows)
