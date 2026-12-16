"""`fcc promote` leaves generated TypeScript prettier-clean."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from fcc_model import promote
from fcc_model.paths import REPO_ROOT


def test_format_runs_prettier_from_the_repo_root(monkeypatch):
    seen: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"], seen["cwd"] = cmd, kwargs["cwd"]
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(promote.shutil, "which", lambda _name: "/bin/npx")
    monkeypatch.setattr(promote.subprocess, "run", fake_run)
    files = [REPO_ROOT / "src/data/generated/modelRankings.ts"]

    promote.format_generated_ts(files)

    assert seen["cmd"] == [
        "/bin/npx",
        "--no-install",
        "prettier",
        "--write",
        str(files[0]),
    ]
    assert seen["cwd"] == REPO_ROOT


def test_missing_node_fails_loudly(monkeypatch):
    monkeypatch.setattr(promote.shutil, "which", lambda _name: None)
    with pytest.raises(promote.FormatError, match="npm install"):
        promote.format_generated_ts([Path("x.ts")])


def test_prettier_failure_is_reported(monkeypatch):
    monkeypatch.setattr(promote.shutil, "which", lambda _name: "/bin/npx")
    monkeypatch.setattr(
        promote.subprocess,
        "run",
        lambda cmd, **_kw: subprocess.CompletedProcess(cmd, 2, "", "boom"),
    )
    with pytest.raises(promote.FormatError, match="boom"):
        promote.format_generated_ts([Path("x.ts")])


def test_projection_rows_carry_expected_games_when_present():
    text = promote.serialize_projections(
        [
            {
                "playerId": "1",
                "projectedPoints": 200.5,
                "floor": 150.0,
                "ceiling": 250.0,
                "games": 13.6,
                "source": "model:point-projections",
            },
            {"playerId": "2", "projectedPoints": 100.0, "source": "model:x"},
        ]
    )

    assert "games: 13.6" in text
    assert text.count("games:") == 1
