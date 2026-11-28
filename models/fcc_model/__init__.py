"""Offline player ranking model (scores → promote)."""

from .projections import (
    ASSUMED_GAMES,
    FLOOR_QUANTILE,
    CEILING_QUANTILE,
    MIN_OBSERVATIONS,
    VALIDATED_POSITIONS,
    build_point_projections_from_scores,
)