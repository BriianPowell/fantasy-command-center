"""The games calibration pass rule."""

from __future__ import annotations

from fcc_model.experiments import games_calibration_experiment as exp


def _short(wins: int = 15, gain: float = 2.0, low: float = 0.5) -> dict[str, float]:
    return {"folds": 19, "fold_wins": wins, "gain_pct": gain, "ci_low": low}


def test_needs_short_season_win_and_no_harm_overall():
    assert exp.passes_rule(_short(), {"ci_low": 0.1})
    assert not exp.passes_rule(_short(wins=14), {"ci_low": 0.1})
    assert not exp.passes_rule(_short(low=-0.1), {"ci_low": 0.1})
    assert not exp.passes_rule(_short(), {"ci_low": -2.0})
    assert not exp.passes_rule({"folds": 0}, {"ci_low": 0.1})
