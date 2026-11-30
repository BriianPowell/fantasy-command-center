"""Unit tests for workbook gates (no data/model required)."""

from fcc_model.config import SeasonModelConfig
from fcc_model.runbook import (
    GateResult,
    evaluate_artifact_gates,
    evaluate_production_gates,
    evaluate_promote_gates,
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


def _projections(*, trusted: bool = True, coverage: float | None = None):
    def block():
        return {
            "n": 100,
            "trusted": trusted,
            "fit": {"intercept": 1.0, "slope": 0.1, "r": 0.5, "r2": 0.25},
            "validation": {"cvImprovement": 5.0, "foldsBeatingBaseline": 3},
            "projections": [],
            "bandCoverage": None
            if coverage is None
            else {
                "n": 100,
                "below": 20.0,
                "above": 20.0,
                "coverage": coverage,
                "byLevel": [60.0, 60.0, 60.0],
            },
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
    # Artifact gate for missing files fails in CI without data;
    # only test the promote slice.
    report = {"season": "2025", "unmatched": 0}
    combined = evaluate_production_gates(config, _scores_meta(), _projections(), report)
    assert any(g.name == "promote_unmatched_within_budget" for g in combined)

    no_report = evaluate_production_gates(config, _scores_meta(), _projections(), None)
    assert not any(g.name == "promote_unmatched_within_budget" for g in no_report)


def test_gates_summary_renders():
    text = gates_summary([GateResult("demo", True, "ok")])
    assert "[PASS]" in text
    assert "demo" in text


def _band_gates(coverage: float) -> dict[str, bool]:
    results = evaluate_artifact_gates(
        _config(), _scores_meta(), _projections(coverage=coverage)
    )
    return {r.name: r.passed for r in results if r.name.endswith("_band_coverage")}


def test_band_coverage_gate_passes_near_nominal():
    gates = _band_gates(59.0)
    assert set(gates) == {
        f"projection_{p}_band_coverage" for p in ("QB", "RB", "WR", "TE")
    }
    assert all(gates.values())


def test_band_coverage_gate_fails_when_bands_miscover():
    assert not any(_band_gates(40.0).values())
    assert not any(_band_gates(85.0).values())
