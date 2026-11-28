import pytest

from fcc_model import pipeline
from fcc_model.config import SeasonModelConfig
from fcc_model.pipeline import BuildOptions, BuildRun, run_build
from fcc_model.pipeline_stages import PipelineError
from fcc_model.runbook import GateResult
from fcc_model.schemas import ExportMeta, IngestSource, StageResult


@pytest.fixture
def stubbed(monkeypatch):
    calls: list[str] = []

    def stage(name):
        def run(*_args, **_kwargs):
            calls.append(name)
            return StageResult(name=name)

        return run

    monkeypatch.setattr(
        pipeline,
        "stage_import",
        lambda c, force: (
            StageResult(name="import"),
            IngestSource(root="/r", origin="env"),
        ),
    )
    monkeypatch.setattr(
        pipeline, "stage_load_context", lambda c: {"seasons": c.seasons}
    )
    for name in ("profiles", "scores", "correlations", "weights", "projections"):
        monkeypatch.setattr(pipeline, f"stage_{name}", stage(name))
    monkeypatch.setattr(
        pipeline,
        "stage_promote",
        lambda c, refresh_sleeper: (
            StageResult(name="promote"),
            ExportMeta(
                target_season=c.target_season, matched=1, ambiguous=0, unmatched=0
            ),
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "evaluate_build_gates",
        lambda c, promoted: [GateResult("stub_gate", True, "ok")],
    )
    monkeypatch.setattr(
        pipeline,
        "write_pipeline_manifest",
        lambda m: "data/model/pipeline_manifest.json",
    )
    return calls


def _config():
    return SeasonModelConfig(seasons=["2024", "2025"], target_season="2025")


def test_build_runs_stages_in_order(stubbed):
    result = BuildRun(_config(), BuildOptions(promote=True)).run()
    assert [s.name for s in result["stages"]] == [
        "import",
        "profiles",
        "scores",
        "correlations",
        "weights",
        "projections",
        "promote",
    ]
    assert result["export"].matched == 1
    assert result["manifest"].ingest_source.root == "/r"
    assert [g.name for g in result["manifest"].gates] == ["stub_gate"]


def test_build_without_promote_has_no_export(stubbed):
    result = run_build(_config())
    assert result["export"] is None
    assert result["stages"][-1].name == "projections"


def test_skip_import_requires_prior_ingest(stubbed, monkeypatch):
    def missing(_name):
        raise FileNotFoundError

    monkeypatch.setattr(pipeline, "load_json_artifact", missing)
    with pytest.raises(PipelineError, match="Missing ingest artifacts"):
        BuildRun(_config(), BuildOptions(skip_import=True)).run()


def test_run_build_scoring_override_does_not_mutate_config(stubbed):
    config = _config()
    run_build(config, scoring="ppr")
    assert config.scoring == "standard"
