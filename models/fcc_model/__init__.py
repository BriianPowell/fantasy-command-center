"""Offline player ranking model (scores → promote)."""

from .projections import (
    ASSUMED_GAMES,
    CEILING_QUANTILE,
    FLOOR_QUANTILE,
    MIN_OBSERVATIONS,
    VALIDATED_POSITIONS,
    build_point_projections_from_scores,
)

__all__ = [
    "ASSUMED_GAMES",
    "CEILING_QUANTILE",
    "FLOOR_QUANTILE",
    "MIN_OBSERVATIONS",
    "VALIDATED_POSITIONS",
    "build_point_projections_from_scores",
]
