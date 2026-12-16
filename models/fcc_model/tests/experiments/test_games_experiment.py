"""The games-played pass rule."""

from __future__ import annotations

from fcc_model.experiments import games_experiment as exp


def test_pass_rule_needs_fold_share_gain_and_interval():
    assert exp.passes_rule(15, 19, 2.0, 0.5)
    assert not exp.passes_rule(13, 19, 2.0, 0.5)
    assert not exp.passes_rule(15, 19, 0.5, 0.5)
    assert not exp.passes_rule(15, 19, 2.0, -0.1)
    assert not exp.passes_rule(0, 0, 2.0, 0.5)
