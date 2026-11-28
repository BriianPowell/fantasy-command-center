"""Python model path — full artifact chain + promote."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .config import SeasonModelConfig
from .io import load_historical_players, load_production_scores, write_json_artifact
from .projections import build_point_projections_from_scores
from .promote import promote_to_prod
from .scores import build_scores_from_historical
from .weights import build_production_weights_artifact


def build_projections_artifact(
    scores: pd.DataFrame, seasons: list[str], *, generated_at: str | None = None
) -> dict[str, Any]:
    return build_point_projections_from_scores(
        scores, seasons, generated_at=generated_at
    )


def run_full_pipeline(
    config: SeasonModelConfig,
    *,
    scoring: str = "standard",
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    """Requires `historical_player_seasons.json` from `fcc import` (and upstream artifacts for gates)."""
    players_df, hist_meta = load_historical_players()
    seasons = config.seasons
    generated_at = hist_meta.get("generatedAt")

    scores_blob = build_scores_from_historical(players_df, seasons, scoring=scoring)
    scores_path = write_json_artifact("player_production_scores.json", scores_blob)

    scores_df = pd.DataFrame(scores_blob["scores"])

    weights_blob = build_production_weights_artifact(
        players_df, seasons, generated_at=generated_at
    )
    weights_path = write_json_artifact(
        "production_weight_validation.json", weights_blob
    )

    projections = build_point_projections_from_scores(
        scores_df, seasons, generated_at=scores_blob.get("generatedAt")
    )
    projections_path = write_json_artifact("point_projections.json", projections)

    out: dict[str, Any] = {
        "paths": {
            "scores": scores_path,
            "weights": weights_path,
            "projections": projections_path,
        },
        "scores": scores_blob,
        "weights": weights_blob,
        "projections": projections,
    }

    if promote:
        out["promote"] = promote_to_prod(
            scores_artifact=scores_blob,
            projections_artifact=projections,
            season=config.target_season,
            refresh_sleeper=refresh_sleeper,
        )

    return out


def run_python_model(
    target_season: str,
    seasons: list[str],
    *,
    projections_artifact: dict[str, Any] | None = None,
    write_projections_json: bool = True,
    projections_filename: str = "point_projections.json",
    promote: bool = False,
    refresh_sleeper: bool = False,
) -> dict[str, Any]:
    scores_df, scores_blob = load_production_scores()
    projections = projections_artifact or build_projections_artifact(
        scores_df, seasons, generated_at=scores_blob.get("generatedAt")
    )

    out: dict[str, Any] = {
        "target_season": target_season,
        "seasons": seasons,
        "projections": projections,
        "scores_meta": scores_blob,
    }

    if write_projections_json:
        out["projections_path"] = write_json_artifact(projections_filename, projections)

    if promote:
        out["promote"] = promote_to_prod(
            scores_artifact=scores_blob,
            projections_artifact=projections,
            season=target_season,
            refresh_sleeper=refresh_sleeper,
        )

    return out