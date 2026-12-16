"""Read/write gitignored model artifacts."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

from .artifact_schemas import validate_artifact
from .paths import DATA_MODEL, display_path, require_artifact


def load_historical_players() -> tuple[pd.DataFrame, dict[str, Any]]:
    path = require_artifact("historical_player_seasons.json")
    blob = json.loads(path.read_text(encoding="utf-8"))
    validate_artifact(path.name, blob)
    players = pd.DataFrame(blob["records"])
    return players, blob


def load_production_scores() -> tuple[pd.DataFrame, dict[str, Any]]:
    path = require_artifact("player_production_scores.json")
    blob = json.loads(path.read_text(encoding="utf-8"))
    validate_artifact(path.name, blob)
    scores = pd.DataFrame(blob["scores"])
    return scores, blob


def load_json_artifact(name: str) -> dict[str, Any]:
    blob = json.loads(require_artifact(name).read_text(encoding="utf-8"))
    validate_artifact(name, blob)
    return blob


def load_optional_json_artifact(name: str) -> dict[str, Any] | None:
    """The artifact, or None when it has not been built."""
    if not (DATA_MODEL / name).is_file():
        return None
    return load_json_artifact(name)


def write_json_artifact(name: str, payload: dict[str, Any]) -> str:
    validate_artifact(name, payload)  # fail before touching disk
    path = DATA_MODEL / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    return display_path(path)
