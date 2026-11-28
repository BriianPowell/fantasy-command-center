"""Unit tests for workbook gates (no data/model required)."""

from fcc_model.config import SeasonModelConfig
from fcc_model.runbook import (
    GateResult,
    evaluate_artifact_gates,
    evaluate_promote_gates,
    evaluate_production_gates,
    gates_summary,
)


def _config() -> SeasonModelConfig:
    return SeasonModelConfig(
        seasons=["2024", "2025"],
        target_season="2025",
        max_unmatched_promote=10,
    )


def _scores_meta():
    return {"seasons": ["2024", "2025"]}


def _projections(*, trusted: bool = True):
    def block():
        return {
            "n": 100,
            "trusted": trusted,
            "fit": {"intercept": 1.0, "slope": 0.1, "r": 0.5, "r2": 0.25},
            "validation": {"cvImprovement": 5.0, "foldsBeatingBaseline": 3},
            "projections": [],
        }

    return {
        "seasons": ["2024", "2025"],
        "positions": {pos: block() for pos in ("QB", "RB", "WR", "TE")},
    }


def test_promote_gates_season_and_unmatched():
    config = _config()
    report = {"season": "2025", "matched": 100, "unmatched": 5, "ambiguous": 0}
    results = evaluate_promote_gates(config, report)
    assert all(g.passed for g in results)

    bad = evaluate_promote_gates(config, {**report, "season": "2024"})
    assert any(g.name == "match_report_target_season" and not g.passed for g in bad)


def test_production_gates_without_match_report_skips_promote_checks():
    config = _config()
    # Artifact gate for missing files will fail in CI without data — only test promote slice
    report = {"season": "2025", "unmatched": 0}
    combined = evaluate_production_gates(config, _scores_meta(), _projections(), report)
    assert any(g.name == "promote_unmatched_within_budget" for g in combined)

    no_report = evaluate_production_gates(config, _scores_meta(), _projections(), None)
    assert not any(g.name == "promote_unmatched_within_budget" for g in no_report)


def test_gates_summary_renders():
    text = gates_summary([GateResult("demo", True, "ok")])
    assert "[PASS]" in text and "demo" in text