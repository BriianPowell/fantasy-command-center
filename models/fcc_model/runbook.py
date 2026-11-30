"""Annual model workbook helpers — validate before promote."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .artifacts import PIPELINE_ARTIFACTS, seasons_aligned
from .config import SeasonModelConfig
from .io import load_json_artifact, load_production_scores
from .paths import DATA_MODEL, GENERATED_TS

# Held-out coverage of the nominal 60% floor/ceiling band (percent).
BAND_COVERAGE_MIN = 50.0
BAND_COVERAGE_MAX = 70.0


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str


def run_pipeline(config: SeasonModelConfig, *, dry_run: bool = False) -> list[str]:
    """Rebuild the model from cached ingest (`fcc build --skip-import`)."""
    line = (
        f"fcc build --skip-import --seasons {config.npm_seasons_flag()} "
        f"--season {config.target_season} --scoring {config.scoring}"
    )
    log = [line]
    if dry_run:
        return log
    from .pipeline import BuildOptions, BuildRun

    BuildRun(config, BuildOptions(skip_import=True)).run()
    log.append(
        "build complete (profiles → scores → correlations → weights → projections)"
    )
    return log


def evaluate_artifact_gates(
    config: SeasonModelConfig,
    scores_meta: dict[str, Any],
    projections: dict[str, Any],
) -> list[GateResult]:
    results: list[GateResult] = []

    missing = [name for name in PIPELINE_ARTIFACTS if not (DATA_MODEL / name).is_file()]
    results.append(
        GateResult(
            "pipeline_artifacts_present",
            not missing,
            "missing: " + ", ".join(missing)
            if missing
            else "all required JSON present",
        )
    )

    for name, ok, detail in seasons_aligned(
        config.seasons, config.target_season, scores_meta, projections
    ):
        results.append(GateResult(name, ok, detail))

    positions = projections.get("positions") or {}
    for pos in config.require_projection_trusted:
        block = positions.get(pos) or {}
        trusted = bool(block.get("trusted"))
        cv = (block.get("validation") or {}).get("cvImprovement")
        results.append(
            GateResult(
                f"projection_{pos}_trusted",
                trusted,
                f"trusted={trusted} cvImprovement={cv}",
            )
        )

        coverage = block.get("bandCoverage")
        if coverage:
            pooled = float(coverage["coverage"])
            results.append(
                GateResult(
                    f"projection_{pos}_band_coverage",
                    BAND_COVERAGE_MIN <= pooled <= BAND_COVERAGE_MAX,
                    f"heldOutCoverage={pooled} "
                    f"(want {BAND_COVERAGE_MIN}-{BAND_COVERAGE_MAX}, nominal 60) "
                    f"byLevel={coverage['byLevel']}",
                )
            )

    return results


def evaluate_promote_gates(
    config: SeasonModelConfig,
    match_report: dict[str, Any] | None,
) -> list[GateResult]:
    results: list[GateResult] = []

    if match_report is None:
        results.append(
            GateResult(
                "match_report_present",
                False,
                "run fcc promote or load app_promote_match_report.json",
            )
        )
        return results

    results.append(GateResult("match_report_present", True, "loaded"))

    season = str(match_report.get("season") or "")
    results.append(
        GateResult(
            "match_report_target_season",
            season == config.target_season,
            f"report_season={season} target={config.target_season}",
        )
    )

    unmatched = int(match_report.get("unmatched") or 0)
    results.append(
        GateResult(
            "promote_unmatched_within_budget",
            unmatched <= config.max_unmatched_promote,
            f"unmatched={unmatched} (budget {config.max_unmatched_promote})",
        )
    )

    return results


def evaluate_production_gates(
    config: SeasonModelConfig,
    scores_meta: dict[str, Any],
    projections: dict[str, Any],
    match_report: dict[str, Any] | None,
) -> list[GateResult]:
    results = evaluate_artifact_gates(config, scores_meta, projections)
    if match_report is not None:
        results.extend(evaluate_promote_gates(config, match_report))
    return results


def generated_export_gate() -> GateResult:
    gen_rank = GENERATED_TS / "modelRankings.ts"
    gen_proj = GENERATED_TS / "modelProjections.ts"
    ok = gen_rank.is_file() and gen_proj.is_file()
    return GateResult(
        "generated_ts_present",
        ok,
        f"modelRankings={gen_rank.is_file()} modelProjections={gen_proj.is_file()}",
    )


def evaluate_build_gates(
    config: SeasonModelConfig, *, promoted: bool | None = None
) -> list[GateResult]:
    """Gate the artifacts currently on disk.

    `promoted=None` auto-detects: promote gates run only if a match report exists.
    """
    _, scores_meta = load_production_scores()
    projections = load_json_artifact("point_projections.json")
    match_report: dict[str, Any] | None = None
    if promoted is not False:
        try:
            match_report = load_json_artifact("app_promote_match_report.json")
        except FileNotFoundError:
            if promoted:
                raise
    results = evaluate_production_gates(config, scores_meta, projections, match_report)
    if match_report is not None:
        results.append(generated_export_gate())
    return results


def gates_summary(results: list[GateResult]) -> str:
    lines = []
    for g in results:
        mark = "PASS" if g.passed else "FAIL"
        lines.append(f"[{mark}] {g.name}: {g.detail}")
    return "\n".join(lines)
