"""Does line / QB context predict next-season output beyond a player's own production?

Issue #33 asks for position scores that blend in offensive-line and QB context.
Before wiring that in, this module tests the claim on the same footing as the shipped
projections: predict next-season fantasy points per game from season N information,
with leave-one-transition-out cross-validation (`transitions.build_transitions`).

For each position the context model (`productionScore` plus the context features from
the #33 acceptance criteria) is compared with the shipped production-only model on
identical rows.

Pre-registered decision rule (fixed before looking at results). Context "helps" a
position/variant only if ALL of:

1. it beats production-only in at least `MIN_FOLD_WINS` held-out transitions,
2. the pooled MAE reduction is at least `MIN_GAIN_PCT` percent, and
3. the bootstrap 95% interval of that reduction excludes zero.

Run: `uv run python -m fcc_model.context_experiment`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .io import load_json_artifact, load_production_scores
from .transitions import build_transitions

MIN_TRAIN = 30
MIN_FOLD_WINS = 3
MIN_GAIN_PCT = 1.0
BOOTSTRAP_DRAWS = 2000
SEED = 0


@dataclass(frozen=True)
class ContextSpec:
    position: str
    features: tuple[str, ...]
    team_basis: str  # "prior" = team in season N; "next" = team in season N+1


SPECS: tuple[ContextSpec, ...] = (
    ContextSpec("QB", ("pass_protection",), "prior"),
    ContextSpec("QB", ("pass_protection",), "next"),
    ContextSpec("RB", ("run_blocking",), "prior"),
    ContextSpec("RB", ("run_blocking",), "next"),
    ContextSpec("WR", ("qb_score", "pass_protection"), "prior"),
    ContextSpec("WR", ("qb_score", "pass_protection"), "next"),
    ContextSpec("TE", ("qb_score", "pass_protection"), "prior"),
    ContextSpec("TE", ("qb_score", "pass_protection"), "next"),
    # D-line pass rush is built from the same DST export (sacks, takeaways) that DEF
    # production uses, so any gain here is partly circular.
    ContextSpec("DEF", ("pass_rush",), "prior"),
)


def _team_lookup(
    profiles: list[dict[str, Any]], field: str
) -> dict[tuple[str, str], float]:
    return {
        (p["team"], p["season"]): float(p[field])
        for p in profiles
        if p.get(field) is not None
    }


def lead_qb_scores(scores: pd.DataFrame) -> dict[tuple[str, str], float]:
    """Production score of each team's highest-scoring qualified QB per season."""
    qbs = scores[(scores["position"] == "QB") & scores["qualified"].astype(bool)]
    leaders = qbs.sort_values(
        ["fantasyPoints", "playerName"], ascending=[False, True]
    ).drop_duplicates(["team", "season"])
    return {
        (row.team, row.season): float(row.productionScore)
        for row in leaders.itertuples()
    }


def context_lookups(
    scores: pd.DataFrame,
    oline: list[dict[str, Any]],
    dline: list[dict[str, Any]],
) -> dict[str, dict[tuple[str, str], float]]:
    return {
        "pass_protection": _team_lookup(oline, "passProtectionScore"),
        "run_blocking": _team_lookup(oline, "runBlockingScore"),
        "pass_rush": _team_lookup(dline, "passRushScore"),
        "qb_score": lead_qb_scores(scores),
    }


def build_context_pairs(
    scores: pd.DataFrame,
    seasons: list[str],
    spec: ContextSpec,
    lookups: dict[str, dict[tuple[str, str], float]],
) -> pd.DataFrame:
    """Season N -> N+1 pairs with season-N context for the chosen team."""
    qualified = scores[scores["qualified"].astype(bool)]
    rows: list[dict[str, Any]] = []
    for transition in build_transitions(seasons):
        from_season, to_season = transition.split("->")
        season_a = qualified[
            (qualified["season"] == from_season)
            & (qualified["position"] == spec.position)
        ]
        season_b = (
            qualified[
                (qualified["season"] == to_season)
                & (qualified["position"] == spec.position)
            ]
            .drop_duplicates("playerName")
            .set_index("playerName")
        )
        for player in season_a.itertuples():
            if player.playerName not in season_b.index:
                continue
            nxt = season_b.loc[player.playerName]
            team = player.team if spec.team_basis == "prior" else nxt["team"]
            context = {
                name: lookups[name].get((team, from_season)) for name in spec.features
            }
            if any(value is None for value in context.values()):
                continue
            rows.append(
                {
                    "transition": transition,
                    "playerName": player.playerName,
                    "productionScore": float(player.productionScore),
                    "fppgNext": float(nxt["fantasyPointsPerGame"]),
                    **context,
                }
            )
    return pd.DataFrame(rows)


def _design(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return np.column_stack(
        [np.ones(len(frame)), *(frame[c].to_numpy(float) for c in columns)]
    )


def _fit(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(
        _design(frame, columns), frame["fppgNext"].to_numpy(float), rcond=None
    )
    return beta


def _abs_errors(beta: np.ndarray, frame: pd.DataFrame, columns: list[str]):
    predicted = _design(frame, columns) @ beta
    return np.abs(frame["fppgNext"].to_numpy(float) - predicted)


def _bootstrap_gain_pct(
    prod_err: np.ndarray, ctx_err: np.ndarray
) -> tuple[float, float, float]:
    """Pooled MAE reduction (percent) of context vs production, with 95% CI."""
    diffs = prod_err - ctx_err
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(diffs), size=(BOOTSTRAP_DRAWS, len(diffs)))
    boot = 100 * diffs[idx].mean(axis=1) / prod_err.mean()
    return (
        float(100 * diffs.mean() / prod_err.mean()),
        float(np.percentile(boot, 2.5)),
        float(np.percentile(boot, 97.5)),
    )


def _coefficient_t_stats(frame: pd.DataFrame, columns: list[str]) -> dict[str, float]:
    """In-sample OLS t-statistics for the non-intercept columns."""
    x = _design(frame, columns)
    y = frame["fppgNext"].to_numpy(float)
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    dof = len(y) - x.shape[1]
    sigma2 = float(((y - x @ beta) ** 2).sum() / dof)
    se = np.sqrt(np.diag(sigma2 * np.linalg.inv(x.T @ x)))
    return {c: float(beta[i + 1] / se[i + 1]) for i, c in enumerate(columns)}


def evaluate_spec(
    scores: pd.DataFrame,
    seasons: list[str],
    spec: ContextSpec,
    lookups: dict[str, dict[tuple[str, str], float]],
) -> dict[str, Any]:
    pairs = build_context_pairs(scores, seasons, spec, lookups)
    prod_cols = ["productionScore"]
    ctx_cols = [*prod_cols, *spec.features]

    base_err: list[np.ndarray] = []
    prod_err: list[np.ndarray] = []
    ctx_err: list[np.ndarray] = []
    fold_wins = 0
    folds = 0
    for transition in build_transitions(seasons):
        train = pairs[pairs["transition"] != transition] if len(pairs) else pairs
        test = pairs[pairs["transition"] == transition] if len(pairs) else pairs
        if len(train) < MIN_TRAIN or test.empty:
            continue
        actual = test["fppgNext"].to_numpy(float)
        base = np.abs(actual - train["fppgNext"].mean())
        prod = _abs_errors(_fit(train, prod_cols), test, prod_cols)
        ctx = _abs_errors(_fit(train, ctx_cols), test, ctx_cols)
        base_err.append(base)
        prod_err.append(prod)
        ctx_err.append(ctx)
        folds += 1
        fold_wins += int(ctx.mean() < prod.mean())

    result: dict[str, Any] = {
        "position": spec.position,
        "context": "+".join(spec.features),
        "team_basis": spec.team_basis,
        "n": len(pairs),
        "folds": folds,
    }
    if folds == 0:
        return {**result, "helps": False, "reason": "too few observations"}

    base_all = np.concatenate(base_err)
    prod_all = np.concatenate(prod_err)
    ctx_all = np.concatenate(ctx_err)
    gain, lo, hi = _bootstrap_gain_pct(prod_all, ctx_all)
    t_stats = _coefficient_t_stats(pairs, ctx_cols)
    helps = fold_wins >= MIN_FOLD_WINS and gain >= MIN_GAIN_PCT and lo > 0
    return {
        **result,
        "mae_baseline": round(float(base_all.mean()), 3),
        "mae_production": round(float(prod_all.mean()), 3),
        "mae_context": round(float(ctx_all.mean()), 3),
        "gain_vs_production_pct": round(gain, 2),
        "gain_ci_low": round(lo, 2),
        "gain_ci_high": round(hi, 2),
        "folds_context_wins": fold_wins,
        "max_abs_context_t": round(
            max(abs(t_stats[c]) for c in spec.features),
            2,
        ),
        "helps": helps,
    }


def run_context_experiment(
    scores: pd.DataFrame,
    oline: list[dict[str, Any]],
    dline: list[dict[str, Any]],
    seasons: list[str],
) -> pd.DataFrame:
    lookups = context_lookups(scores, oline, dline)
    return pd.DataFrame(
        [evaluate_spec(scores, seasons, spec, lookups) for spec in SPECS]
    )


def main() -> None:
    scores, meta = load_production_scores()
    oline = load_json_artifact("team_oline_profiles.json")["profiles"]
    dline = load_json_artifact("team_dline_profiles.json")["profiles"]
    table = run_context_experiment(scores, oline, dline, meta["seasons"])
    with pd.option_context("display.width", 200, "display.max_columns", None):
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
