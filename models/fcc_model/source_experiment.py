"""Should nflverse replace FantasyPros as the model's source of player seasons?

Decision 0 of the model-enhancement plan. Two separate questions, because they have
different standards of proof:

1. Source equivalence (non-inferiority). Over the seasons both cover (2021-2025), is a
   projection built from nflverse as good as one built from FantasyPros? "Replace"
   only needs "not worse", so the test is non-inferiority, not superiority.
2. Long history (superiority). With the source swapped, does fitting on 2006-2025
   instead of 2021-2025 improve held-out accuracy?

Pre-registered decision rule (written before the first run):

Test set. The four held-out transitions 2021->22 ... 2024->25, restricted to players
qualified in both seasons in BOTH sources (matched by suffix-insensitive name and
position), so every arm predicts exactly the same player-seasons. Reference model for
all arms: next-season points per game regressed on this season's, per position (the
shipped form).

Arms.
  fp5         FantasyPros table, fit on its other three transitions.
  nfl5        nflverse restricted to 2021-2025, same leave-one-transition-out fit.
  nfl20       nflverse 2006-2025, fit on every other transition.
  nfl20_past  nflverse 2006-2025, fit only on transitions before the test one
              (an honest forecasting check on nfl20; descriptive, not a gate).

Each arm is scored against BOTH truths (nflverse next-season points per game and
FantasyPros next-season points per game), so neither source's definition of "actual"
favours it.

Q1 passes only if ALL of:
  a. nfl5 is non-inferior to fp5 at every position under both truths, where
     non-inferior means the bootstrap 95% lower bound of the MAE gain is above
     -`NON_INFERIORITY_PCT` (-1%): the data cannot rule out nfl5 being 1% worse
     or more;
  b. per season, nflverse and FantasyPros points per game for matched players
     correlate at least `MIN_CORRELATION` (0.99) with mean absolute difference at
     most `MAX_MEAN_ABS_DIFF` (0.5 points per game);
  c. nflverse has a row for at least `MIN_COVERAGE` (98%) of FantasyPros'
     qualified player-seasons.

Q2 (only evaluated if Q1 passes): the long window "helps" only if the position-pooled
MAE gain of nfl20 over nfl5 is at least `MIN_GAIN_PCT` (1%) and its 95% interval
excludes zero (errors are divided by each position's nfl5 MAE before pooling so no
position dominates). Position-level results are shown but are not the gate.

Verdict.
  Q1 fails                -> keep FantasyPros.
  Q1 passes, Q2 fails     -> switch to nflverse, keep the five-season window.
  Q1 passes, Q2 passes    -> switch to nflverse with the long window.

Post-hoc diagnostic (added after seeing the first results, so descriptive only):
`recency_diagnostic` fits nflverse on transitions within k seasons of the test one, to
show whether older seasons help or hurt.

Run: `uv run python -m fcc_model.source_experiment`.
"""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd

from .context_experiment import _bootstrap_gain_pct
from .history_experiment import POSITIONS, build_pairs, ols, season_table
from .io import load_json_artifact, load_production_scores
from .long_history import available_seasons, build_long_table
from .names import normalize_name, strip_generational_suffix

NON_INFERIORITY_PCT = 1.0
MIN_CORRELATION = 0.99
MAX_MEAN_ABS_DIFF = 0.5
MIN_COVERAGE = 0.98
MIN_GAIN_PCT = 1.0
MIN_TRAIN = 30

MODEL = ols(["fppg"])
ARMS = ("fp5", "nfl5", "nfl20", "nfl20_past")
TRUTHS = ("nflverse", "fantasypros")


def player_key(name: str) -> str:
    """Suffix-insensitive name key; nflverse ids after `|` are dropped."""
    return normalize_name(strip_generational_suffix(name.split("|")[0]))


def with_keys(frame: pd.DataFrame, position: str) -> pd.DataFrame:
    out = frame.copy()
    out["key"] = out["playerName"].map(player_key) + "|" + position
    return out.drop_duplicates(["key", "transition"], keep=False)


def source_agreement(fp_table: pd.DataFrame, nfl_table: pd.DataFrame) -> pd.DataFrame:
    """Per season: coverage of FantasyPros rows by nflverse and points agreement."""
    fp = fp_table[
        fp_table["qualified"].astype(bool) & fp_table["position"].isin(POSITIONS)
    ].copy()
    fp["key"] = fp["playerName"].map(player_key) + "|" + fp["position"]
    nfl = nfl_table.copy()
    nfl["key"] = nfl["playerName"].map(player_key) + "|" + nfl["position"]
    nfl = nfl.drop_duplicates(["key", "season"], keep=False)
    rows = []
    for season, group in fp.groupby("season"):
        joined = group.merge(
            nfl[nfl["season"] == season][["key", "fppg", "qualified"]],
            on="key",
            suffixes=("_fp", "_nfl"),
        )
        diff = (joined["fppg_nfl"] - joined["fppg_fp"]).abs()
        both = joined[joined["qualified_nfl"].astype(bool)]
        rows.append(
            {
                "season": season,
                "fp_rows": len(group),
                "coverage": round(len(joined) / len(group), 4),
                "corr": round(float(joined["fppg_fp"].corr(joined["fppg_nfl"])), 4),
                "mean_abs_diff": round(float(diff.mean()), 3),
                "nflverse_only_qualified": int(
                    nfl[(nfl["season"] == season) & nfl["qualified"].astype(bool)][
                        "key"
                    ]
                    .isin(group["key"])
                    .eq(False)
                    .sum()
                ),
                "matched_qualified": len(both),
            }
        )
    return pd.DataFrame(rows)


def collect_errors(
    fp_pairs: pd.DataFrame,
    nfl_pairs: pd.DataFrame,
    nfl_window_pairs: pd.DataFrame,
    transitions: list[str],
) -> dict[tuple[str, str], np.ndarray]:
    """Absolute errors per (arm, truth) over the shared test player-seasons."""
    errors: dict[tuple[str, str], list[np.ndarray]] = {
        (arm, truth): [] for arm in ARMS for truth in TRUTHS
    }
    for transition in transitions:
        fp_test = fp_pairs[fp_pairs["transition"] == transition]
        nfl_test = nfl_pairs[nfl_pairs["transition"] == transition]
        common = sorted(set(fp_test["key"]) & set(nfl_test["key"]))
        if not common:
            continue
        fp_test = fp_test.set_index("key").loc[common].reset_index()
        nfl_test = nfl_test.set_index("key").loc[common].reset_index()
        window_test = nfl_test  # same rows; the window only limits training data
        trains = {
            "fp5": (fp_pairs[fp_pairs["transition"] != transition], fp_test),
            "nfl5": (
                nfl_window_pairs[nfl_window_pairs["transition"] != transition],
                window_test,
            ),
            "nfl20": (nfl_pairs[nfl_pairs["transition"] != transition], nfl_test),
            "nfl20_past": (nfl_pairs[nfl_pairs["transition"] < transition], nfl_test),
        }
        truth = {
            "nflverse": nfl_test["fppgNext"].to_numpy(float),
            "fantasypros": fp_test["fppgNext"].to_numpy(float),
        }
        for arm, (train, test) in trains.items():
            if len(train) < MIN_TRAIN:
                continue
            predicted = MODEL(train, test)
            for name, actual in truth.items():
                errors[(arm, name)].append(np.abs(actual - predicted))
    return {
        key: np.concatenate(parts) if parts else np.array([])
        for key, parts in errors.items()
    }


def gain_summary(reference: np.ndarray, challenger: np.ndarray) -> dict[str, float]:
    gain, low, high = _bootstrap_gain_pct(reference, challenger)
    return {
        "mae_reference": round(float(reference.mean()), 3),
        "mae_challenger": round(float(challenger.mean()), 3),
        "gain_pct": round(gain, 2),
        "ci_low": round(low, 2),
        "ci_high": round(high, 2),
    }


def is_non_inferior(summary: dict[str, float]) -> bool:
    return summary["ci_low"] > -NON_INFERIORITY_PCT


def long_window_helps(summary: dict[str, float]) -> bool:
    return summary["gain_pct"] >= MIN_GAIN_PCT and summary["ci_low"] > 0


def run(
    fp_table: pd.DataFrame, nfl_table: pd.DataFrame, window: list[str]
) -> dict[str, Any]:
    nfl_window = nfl_table[nfl_table["season"].isin(window)]
    transitions = [f"{a}->{b}" for a, b in pairwise(window)]
    per_position: list[dict[str, Any]] = []
    pooled_ref: list[np.ndarray] = []
    pooled_chal: list[np.ndarray] = []
    for position in POSITIONS:
        fp_pairs = with_keys(
            build_pairs(fp_table, window, position, with_prev=False), position
        )
        nfl_pairs = with_keys(
            build_pairs(
                nfl_table,
                sorted(nfl_table["season"].unique()),
                position,
                with_prev=False,
            ),
            position,
        )
        nfl_window_pairs = with_keys(
            build_pairs(nfl_window, window, position, with_prev=False), position
        )
        errors = collect_errors(fp_pairs, nfl_pairs, nfl_window_pairs, transitions)
        per_position.extend(
            {
                "position": position,
                "truth": truth,
                "n": len(errors[("fp5", truth)]),
                "q1_nfl5_vs_fp5": gain_summary(
                    errors[("fp5", truth)], errors[("nfl5", truth)]
                ),
                "q2_nfl20_vs_nfl5": gain_summary(
                    errors[("nfl5", truth)], errors[("nfl20", truth)]
                ),
                "nfl20_past_vs_nfl5": gain_summary(
                    errors[("nfl5", truth)], errors[("nfl20_past", truth)]
                ),
            }
            for truth in TRUTHS
        )
        scale = errors[("nfl5", "nflverse")].mean()
        pooled_ref.append(errors[("nfl5", "nflverse")] / scale)
        pooled_chal.append(errors[("nfl20", "nflverse")] / scale)
    pooled = gain_summary(np.concatenate(pooled_ref), np.concatenate(pooled_chal))
    return {"positions": per_position, "pooled_long_window": pooled}


def recency_diagnostic(
    nfl_table: pd.DataFrame, window: list[str], ks: tuple[int, ...] = (3, 5, 8, 12)
) -> pd.DataFrame:
    """Post-hoc: MAE on the test transitions when training only on nearby seasons."""
    seasons = sorted(nfl_table["season"].unique())
    transitions = [f"{a}->{b}" for a, b in pairwise(window)]
    rows = []
    for position in POSITIONS:
        pairs = with_keys(
            build_pairs(nfl_table, seasons, position, with_prev=False), position
        )
        start = pairs["transition"].str[:4].astype(int)
        errors: dict[str, list[np.ndarray]] = {f"within_{k}y": [] for k in ks}
        errors["all_years"] = []
        for transition in transitions:
            test = pairs[pairs["transition"] == transition]
            actual = test["fppgNext"].to_numpy(float)
            year = int(transition[:4])
            other = pairs["transition"] != transition
            errors["all_years"].append(np.abs(actual - MODEL(pairs[other], test)))
            for k in ks:
                near = other & ((start - year).abs() <= k)
                errors[f"within_{k}y"].append(np.abs(actual - MODEL(pairs[near], test)))
        rows.append(
            {
                "position": position,
                **{
                    label: round(float(np.concatenate(parts).mean()), 3)
                    for label, parts in errors.items()
                },
            }
        )
    return pd.DataFrame(rows)


def verdict(agreement: pd.DataFrame, results: dict[str, Any]) -> dict[str, Any]:
    agreement_ok = bool(
        (agreement["corr"] >= MIN_CORRELATION).all()
        and (agreement["mean_abs_diff"] <= MAX_MEAN_ABS_DIFF).all()
    )
    coverage_ok = bool((agreement["coverage"] >= MIN_COVERAGE).all())
    non_inferior = all(
        is_non_inferior(row["q1_nfl5_vs_fp5"]) for row in results["positions"]
    )
    q1 = agreement_ok and coverage_ok and non_inferior
    q2 = long_window_helps(results["pooled_long_window"])
    if not q1:
        decision = "keep FantasyPros"
    elif q2:
        decision = "switch to nflverse with the long window"
    else:
        decision = "switch to nflverse, keep the five-season window"
    return {
        "agreement_ok": agreement_ok,
        "coverage_ok": coverage_ok,
        "non_inferior_everywhere": non_inferior,
        "q1_passes": q1,
        "q2_passes": q2,
        "decision": decision,
    }


def main() -> None:
    scores, meta = load_production_scores()
    records = load_json_artifact("historical_player_seasons.json")["records"]
    fp_table = season_table(scores, records)
    seasons = [str(season) for season in available_seasons()]
    nfl_table = build_long_table(available_seasons())
    window = [str(season) for season in meta["seasons"]]
    agreement = source_agreement(fp_table, nfl_table)
    results = run(fp_table, nfl_table, window)
    with pd.option_context("display.width", 220, "display.max_columns", None):
        print(f"window {window[0]}-{window[-1]}, nflverse {seasons[0]}-{seasons[-1]}")
        print("\nSource agreement (FantasyPros qualified rows)")
        print(agreement.to_string(index=False))
        print("\nPer position, per truth (gain > 0 means the challenger is better)")
        for row in results["positions"]:
            print(row["position"], row["truth"], "n =", row["n"])
            for label in ("q1_nfl5_vs_fp5", "q2_nfl20_vs_nfl5", "nfl20_past_vs_nfl5"):
                print("   ", label, row[label])
        print("\nPooled long window (nfl20 vs nfl5)", results["pooled_long_window"])
        print("\nRecency diagnostic (post-hoc): MAE by training window")
        print(recency_diagnostic(nfl_table, window).to_string(index=False))
        print("\nVerdict", verdict(agreement, results))


if __name__ == "__main__":
    main()
