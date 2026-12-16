"""Decision logic and key matching for the nflverse-vs-FantasyPros experiment."""

from __future__ import annotations

import pandas as pd

from fcc_model.experiments import source_experiment as exp


def _agreement(**overrides: float) -> pd.DataFrame:
    row = {"corr": 0.998, "mean_abs_diff": 0.1, "coverage": 0.99}
    return pd.DataFrame([{**row, **overrides}])


def _results(q1_low: float, pooled_gain: float, pooled_low: float) -> dict:
    summary = {"gain_pct": 0.0, "ci_low": q1_low, "ci_high": 1.0}
    return {
        "positions": [{"q1_nfl5_vs_fp5": summary}],
        "pooled_long_window": {
            "gain_pct": pooled_gain,
            "ci_low": pooled_low,
            "ci_high": pooled_gain + 1,
        },
    }


def test_player_key_ignores_suffix_case_and_nflverse_id():
    assert exp.player_key("Marvin Harrison Jr.|00-0039") == exp.player_key(
        "marvin harrison"
    )


def test_with_keys_drops_ambiguous_names_within_a_transition():
    frame = pd.DataFrame(
        {
            "playerName": ["Same Name|1", "Same Name|2", "Solo Guy|3"],
            "transition": ["2024->2025"] * 3,
        }
    )

    keys = exp.with_keys(frame, "WR")

    assert list(keys["key"]) == ["sologuy|WR"]


def test_source_agreement_ignores_kickers_and_defenses():
    fp = pd.DataFrame(
        {
            "playerName": ["Ann Back", "Kay Kicker"],
            "position": ["RB", "K"],
            "season": ["2025", "2025"],
            "qualified": [True, True],
            "fppg": [10.0, 8.0],
        }
    )
    nfl = pd.DataFrame(
        {
            "playerName": ["Ann Back|1"],
            "position": ["RB"],
            "season": ["2025"],
            "qualified": [True],
            "fppg": [10.1],
        }
    )

    result = exp.source_agreement(fp, nfl)

    assert result.loc[0, "fp_rows"] == 1
    assert result.loc[0, "coverage"] == 1.0


def test_verdict_keeps_fantasypros_when_coverage_is_short():
    result = exp.verdict(_agreement(coverage=0.95), _results(0.5, 2.0, 1.0))

    assert result["decision"] == "keep FantasyPros"


def test_verdict_keeps_fantasypros_when_not_non_inferior():
    result = exp.verdict(_agreement(), _results(-1.5, 2.0, 1.0))

    assert result["decision"] == "keep FantasyPros"


def test_verdict_switches_with_short_window_unless_long_history_helps():
    short = exp.verdict(_agreement(), _results(0.0, -2.0, -3.0))
    long = exp.verdict(_agreement(), _results(0.0, 2.0, 0.5))

    assert short["decision"] == "switch to nflverse, keep the five-season window"
    assert long["decision"] == "switch to nflverse with the long window"
