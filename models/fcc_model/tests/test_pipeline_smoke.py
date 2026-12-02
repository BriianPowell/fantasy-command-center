"""End-to-end `fcc build` on synthetic CSVs (no vendor data, no network)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from synthetic_source import write_synthetic_source

from fcc_model.artifact_schemas import ARTIFACT_MODELS
from fcc_model.artifacts import ADVANCED_ARTIFACTS, PIPELINE_ARTIFACTS
from fcc_model.schemas import PipelineManifest

SEASONS = ["2022", "2023", "2024", "2025"]
VOLATILE_KEYS = {"generatedAt", "importedAt", "mtimeUtc", "sizeKb"}


def _run(model_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "FCC_DATA_MODEL": str(model_dir)}
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, "-m", "fcc_model", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _build_args(source: Path, *extra: str) -> list[str]:
    return [
        "build",
        "--source",
        str(source),
        "--seasons",
        ",".join(SEASONS),
        "--season",
        SEASONS[-1],
        *extra,
    ]


def _stable(value):
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items() if k not in VOLATILE_KEYS}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("synthetic-raw")
    write_synthetic_source(root, SEASONS)
    return root


@pytest.fixture(scope="module")
def built(source, tmp_path_factory) -> Path:
    model_dir = tmp_path_factory.mktemp("model")
    result = _run(model_dir, *_build_args(source))
    assert result.returncode == 0, result.stdout + result.stderr
    return model_dir


def test_build_writes_every_pipeline_artifact(built: Path):
    for name in PIPELINE_ARTIFACTS:
        assert (built / name).is_file(), f"missing {name}"


def test_build_with_advanced_reports_writes_the_context_artifacts(built: Path):
    for name in ADVANCED_ARTIFACTS:
        assert (built / name).is_file(), f"missing {name}"


def test_every_registered_artifact_matches_its_contract(built: Path):
    for name, model in ARTIFACT_MODELS.items():
        path = built / name
        if path.is_file():
            model.model_validate(json.loads(path.read_text(encoding="utf-8")))


def test_manifest_records_the_run(built: Path):
    manifest = PipelineManifest.model_validate(
        json.loads((built / "pipeline_manifest.json").read_text(encoding="utf-8"))
    )
    assert manifest.seasons == SEASONS
    assert manifest.target_season == SEASONS[-1]
    assert [s.name for s in manifest.stages] == [
        "import",
        "profiles",
        "scores",
        "correlations",
        "weights",
        "projections",
    ]
    assert manifest.export is None
    assert all(
        a.present for a in manifest.artifacts if a.name != "pipeline_manifest.json"
    )


def test_projection_fits_are_trusted_on_signal_bearing_data(built: Path):
    projections = json.loads(
        (built / "point_projections.json").read_text(encoding="utf-8")
    )
    for position in ("QB", "RB", "WR", "TE"):
        block = projections["positions"][position]
        assert block["trusted"] is True, position
        assert block["fit"]["slope"] > 0
        assert block["projections"], position


def test_every_team_has_oline_and_dline_profiles_each_season(built: Path):
    for name in ("team_oline_profiles.json", "team_dline_profiles.json"):
        profiles = json.loads((built / name).read_text(encoding="utf-8"))["profiles"]
        for season in SEASONS:
            assert len({p["team"] for p in profiles if p["season"] == season}) == 32


def test_build_is_deterministic(source, built, tmp_path):
    second = tmp_path / "second"
    result = _run(second, *_build_args(source))
    assert result.returncode == 0, result.stdout + result.stderr
    for name in PIPELINE_ARTIFACTS:
        first_blob = json.loads((built / name).read_text(encoding="utf-8"))
        second_blob = json.loads((second / name).read_text(encoding="utf-8"))
        assert _stable(first_blob) == _stable(second_blob), name


def test_skip_import_reuses_cached_ingest(source, tmp_path):
    model_dir = tmp_path / "model"
    assert _run(model_dir, *_build_args(source)).returncode == 0
    result = _run(model_dir, *_build_args(source, "--skip-import"))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "import: skipped" in result.stdout


def test_skip_import_without_prior_ingest_fails_clearly(source, tmp_path):
    result = _run(tmp_path / "empty", *_build_args(source, "--skip-import"))
    assert result.returncode != 0
    assert "Missing ingest artifacts" in result.stderr


def test_header_drift_fails_the_build_before_writing_artifacts(source, tmp_path):
    drifted = tmp_path / "drifted"
    write_synthetic_source(drifted, SEASONS)
    target = next((drifted / SEASONS[-1]).glob("*Statistics_QB.csv"))
    text = target.read_text(encoding="utf-8")
    target.write_text(text.replace('"PCT"', '"PERCENT"', 1), encoding="utf-8")

    model_dir = tmp_path / "model"
    result = _run(model_dir, *_build_args(drifted))
    assert result.returncode != 0
    assert "validation error" in result.stderr
    assert not (model_dir / "historical_player_seasons.json").exists()


def test_build_records_passing_gates_in_the_manifest(built: Path):
    manifest = PipelineManifest.model_validate_json(
        (built / "pipeline_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest.gates
    failed = [g.name for g in manifest.gates if not g.passed]
    assert not failed, failed


def test_gates_command_passes_on_a_good_build(built: Path):
    result = _run(
        built,
        "gates",
        "--seasons",
        ",".join(SEASONS),
        "--season",
        SEASONS[-1],
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAIL" not in result.stdout


def test_build_exits_nonzero_when_a_gate_fails(source, tmp_path):
    # One season transition cannot cross-validate, so projections stay untrusted.
    result = _run(tmp_path, *_build_args(source)[:5], "--seasons", "2024,2025")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "gates failed" in result.stderr
    assert (tmp_path / "point_projections.json").is_file()
    manifest = PipelineManifest.model_validate_json(
        (tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8")
    )
    assert any(not g.passed for g in manifest.gates)


def test_build_without_advanced_reports_still_ships(source, tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(source, raw)
    for advanced in raw.rglob("*Advanced_Stats_Report*"):
        advanced.unlink()
    model_dir = tmp_path / "model"

    result = _run(model_dir, *_build_args(raw))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAIL" not in result.stdout
    for name in PIPELINE_ARTIFACTS:
        assert (model_dir / name).is_file(), f"missing {name}"
    for name in ("team_oline_profiles.json", "team_dline_profiles.json"):
        assert not (model_dir / name).exists()
    manifest = PipelineManifest.model_validate_json(
        (model_dir / "pipeline_manifest.json").read_text(encoding="utf-8")
    )
    skipped = {s.name for s in manifest.stages if s.skipped}
    assert skipped == {"profiles", "correlations"}
