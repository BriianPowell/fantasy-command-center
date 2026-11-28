"""Load ingest inputs: CSV (fresh) or cached artifacts."""

from __future__ import annotations

import sys
from typing import Any

from fcc_model.io import load_json_artifact
from fcc_model.paths import require_artifact

from .load import NoSeasonsError, load_season_data
from .source import SourceResolutionError


def _from_artifacts(seasons: list[str] | None) -> dict[str, Any]:
    hist = load_json_artifact("historical_player_seasons.json")
    adv = load_json_artifact("advanced_player_rows.json")
    try:
        manifest = load_json_artifact("ingest_manifest.json")
    except FileNotFoundError:
        manifest = {}

    available = hist.get("seasons") or []
    if seasons:
        missing = [s for s in seasons if s not in available]
        if missing:
            raise FileNotFoundError(f"historical data missing seasons: {missing}")
        selected = [s for s in seasons if s in available]
    else:
        selected = list(available)

    adv_seasons = adv.get("seasons") or []
    if any(s not in adv_seasons for s in selected):
        raise FileNotFoundError(
            "advanced_player_rows.json missing seasons — re-run `fcc import`"
        )

    records = adv.get("records") or []
    advanced = [r for r in records if r.get("season") in selected]
    players = [r for r in hist.get("records") or [] if r.get("season") in selected]
    source = manifest.get("source") or adv.get("source") or {}

    return {
        "root": source.get("root", ""),
        "origin": source.get("origin", "artifacts"),
        "available": available,
        "seasons": selected,
        "players": players,
        "advanced": advanced,
        "errors": [],
        "errorCount": 0,
        "importedAt": hist.get("generatedAt") or adv.get("generatedAt"),
        "manifestSeasons": manifest.get("seasons"),
    }


def load_model_season_data(
    *,
    source_arg: str | None = None,
    seasons: list[str] | None = None,
    prefer_artifacts: bool = True,
) -> dict[str, Any]:
    """Players + advanced rows for profiles/correlations."""
    if prefer_artifacts:
        try:
            require_artifact("historical_player_seasons.json")
            require_artifact("advanced_player_rows.json")
            return _from_artifacts(seasons)
        except FileNotFoundError:
            pass

    try:
        return load_season_data(source_arg=source_arg, seasons=seasons)
    except SourceResolutionError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    except NoSeasonsError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
