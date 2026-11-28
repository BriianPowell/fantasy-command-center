"""Line ↔ player relationships and derived correlation weights."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .profiles import build_offensive_line_profiles
from .stats import linear_regression, mean, mean_absolute_error, pearson, rnd

MIN_OBSERVATIONS = 30


def _is_trusted(validation: dict[str, Any], n: int) -> bool:
    return (
        n >= MIN_OBSERVATIONS
        and validation["cvImprovement"] > 0
        and validation["foldsBeatingBaseline"] > len(validation["folds"]) / 2
    )


def _leaders_by_team(
    scores: list[dict[str, Any]], season: str, position: str
) -> dict[str, dict[str, Any]]:
    leaders: dict[str, dict[str, Any]] = {}
    for score in scores:
        if (
            score.get("season") != season
            or score.get("position") != position
            or not score.get("qualified")
        ):
            continue
        team = score.get("team")
        if not team:
            continue
        current = leaders.get(team)
        if not current or score.get("fantasyPoints", 0) > current.get(
            "fantasyPoints", 0
        ):
            leaders[team] = score
    return leaders


def _collect_pairs(
    *,
    seasons: list[str],
    scores: list[dict[str, Any]],
    oline_by_season: dict[str, dict[str, dict[str, Any]]],
    driver: Callable[..., float | None],
    position: str,
    lead: bool,
) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    for season in seasons:
        oline = oline_by_season.get(season)
        if not oline:
            continue
        targets = (
            list(_leaders_by_team(scores, season, position).values())
            if lead
            else [
                s
                for s in scores
                if s.get("season") == season
                and s.get("position") == position
                and s.get("qualified")
            ]
        )
        for target in targets:
            x = driver(
                season=season,
                team=target.get("team"),
                oline=oline,
                scores=scores,
            )
            if x is None:
                continue
            pairs.append(
                {
                    "season": season,
                    "x": x,
                    "y": target["productionScore"],
                    "label": target.get("playerName"),
                    "team": target.get("team"),
                }
            )
    return pairs


def _hold_out_season(
    pairs: list[dict[str, Any]], seasons: list[str], test_season: str
) -> dict[str, Any] | None:
    train = [p for p in pairs if p["season"] != test_season]
    test = [p for p in pairs if p["season"] == test_season]
    if len(train) < MIN_OBSERVATIONS or not test:
        return None
    fit = linear_regression([p["x"] for p in train], [p["y"] for p in train])
    train_mean = mean([p["y"] for p in train])
    actual = [p["y"] for p in test]
    predicted = [fit.intercept + fit.slope * p["x"] for p in test]
    mae = mean_absolute_error(actual, predicted)
    baseline_mae = mean_absolute_error(actual, [train_mean] * len(actual))
    improvement = (
        0.0 if baseline_mae == 0 else rnd((baseline_mae - mae) / baseline_mae * 100, 1)
    )
    return {
        "testSeason": test_season,
        "trainSeasons": [s for s in seasons if s != test_season],
        "n": len(test),
        "mae": rnd(mae, 2),
        "baselineMae": rnd(baseline_mae, 2),
        "improvement": improvement,
    }


def _analyze(pairs: list[dict[str, Any]], seasons: list[str]) -> dict[str, Any]:
    xs = [p["x"] for p in pairs]
    ys = [p["y"] for p in pairs]
    fit = linear_regression(xs, ys)
    by_season = []
    for season in seasons:
        season_pairs = [p for p in pairs if p["season"] == season]
        by_season.append(
            {
                "season": season,
                "n": len(season_pairs),
                "r": rnd(
                    pearson(
                        [p["x"] for p in season_pairs], [p["y"] for p in season_pairs]
                    ),
                    3,
                ),
            }
        )
    folds = [
        f
        for f in (_hold_out_season(pairs, seasons, s) for s in seasons)
        if f is not None
    ]
    cv_improvement = rnd(mean([f["improvement"] for f in folds]), 1) if folds else 0
    validation = {
        "cvImprovement": cv_improvement,
        "folds": folds,
        "foldsBeatingBaseline": sum(1 for f in folds if f["improvement"] > 0),
        "latestSeason": next(
            (f for f in folds if f["testSeason"] == seasons[-1]),
            None,
        ),
    }
    return {
        "n": len(pairs),
        "r": rnd(fit.r, 3),
        "r2": rnd(fit.r2, 3),
        "slope": rnd(fit.slope, 3),
        "intercept": rnd(fit.intercept, 2),
        "bySeason": by_season,
        "validation": validation,
        "trusted": _is_trusted(validation, len(pairs)),
    }


def _derive_weights(drivers: dict[str, dict[str, Any]]) -> dict[str, float]:
    weights: dict[str, float] = {"historicalProduction": 1.0}
    for name, result in drivers.items():
        share = result["r2"] if result.get("trusted") else 0
        weights[name] = rnd(share, 3)
        weights["historicalProduction"] -= share
    weights["historicalProduction"] = rnd(weights["historicalProduction"], 3)
    return weights


def build_correlations(
    *,
    seasons: list[str],
    advanced: list[dict[str, Any]],
    imported_at: str,
    scores: list[dict[str, Any]],
) -> dict[str, Any]:
    oline_by_season = {
        season: {
            p["team"]: p
            for p in build_offensive_line_profiles(
                season=season, advanced=advanced, imported_at=imported_at
            )
        }
        for season in seasons
    }

    def from_oline(key: str) -> Callable[..., float | None]:
        def driver(*, team: str | None, oline: dict, **_kwargs: Any) -> float | None:
            if not team:
                return None
            profile = oline.get(team)
            if not profile:
                return None
            return profile.get(key)

        return driver

    def from_lead_qb(
        *, season: str, team: str | None, scores: list[dict[str, Any]], **_kwargs: Any
    ) -> float | None:
        if not team:
            return None
        leader = _leaders_by_team(scores, season, "QB").get(team)
        return leader.get("productionScore") if leader else None

    shared = {"seasons": seasons, "scores": scores, "oline_by_season": oline_by_season}
    relationships = {
        "passProtectionToQb": {
            "description": "team pass-protection score -> lead QB production score",
            "caveat": (
                "the pass-protection proxy is derived from QB pressure data, so a "
                "quick-release "
                "passer flatters his own line; treat this as an upper bound"
            ),
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_oline("passProtectionScore"),
                    position="QB",
                    lead=True,
                ),
                seasons,
            ),
        },
        "runBlockingToQb": {
            "description": "team run-blocking score -> lead QB production score",
            "caveat": (
                "derived entirely from RB carries, so the QB cannot influence it; "
                "a confound-free lower bound on the line effect"
            ),
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_oline("runBlockingScore"),
                    position="QB",
                    lead=True,
                ),
                seasons,
            ),
        },
        "olineToQb": {
            "description": "combined O-line score -> lead QB production score",
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_oline("normalizedScore"),
                    position="QB",
                    lead=True,
                ),
                seasons,
            ),
        },
        "qbToLeadWr": {
            "description": "lead QB production score -> lead WR production score",
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_lead_qb,
                    position="WR",
                    lead=True,
                ),
                seasons,
            ),
        },
        "qbToWr": {
            "description": (
                "lead QB production score -> every qualified WR production score"
            ),
            "caveat": (
                "includes WR3s and depth pieces, whose usage is driven more by role "
                "than by passer"
            ),
            **_analyze(
                _collect_pairs(
                    **shared, driver=from_lead_qb, position="WR", lead=False
                ),
                seasons,
            ),
        },
        "qbToLeadTe": {
            "description": "lead QB production score -> lead TE production score",
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_lead_qb,
                    position="TE",
                    lead=True,
                ),
                seasons,
            ),
        },
        "qbToTe": {
            "description": (
                "lead QB production score -> every qualified TE production score"
            ),
            **_analyze(
                _collect_pairs(
                    **shared, driver=from_lead_qb, position="TE", lead=False
                ),
                seasons,
            ),
        },
        "runBlockingToRb": {
            "description": "team run-blocking score -> lead RB production score",
            **_analyze(
                _collect_pairs(
                    **shared,
                    driver=from_oline("runBlockingScore"),
                    position="RB",
                    lead=True,
                ),
                seasons,
            ),
        },
    }
    weights = {
        "QB": _derive_weights({"offensiveLine": relationships["olineToQb"]}),
        "RB": _derive_weights({"offensiveLine": relationships["runBlockingToRb"]}),
        "WR": _derive_weights({"quarterback": relationships["qbToLeadWr"]}),
        "TE": _derive_weights({"quarterback": relationships["qbToLeadTe"]}),
    }
    return {"relationships": relationships, "weights": weights}
