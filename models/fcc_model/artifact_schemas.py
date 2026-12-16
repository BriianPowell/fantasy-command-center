"""Pydantic contracts for `data/model/*.json` artifacts.

The numeric core works on plain dicts (exact parity with the Node-era output).
These models are the boundary contract: `io.py` validates every artifact on write
and on read, so a stale, hand-edited, or half-written file fails with a clear
field-level error instead of a `KeyError` several stages later.

Validation never rewrites payloads — the original dict is what lands on disk.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from .row_schemas import AdvancedPlayerRow, HistoricalPlayerSeason, SourceStamp
from .schemas import CamelModel as _Strict


class _Open(BaseModel):
    """camelCase keys, unknown keys tolerated (variable per-source stat columns)."""

    model_config = ConfigDict(
        extra="allow", alias_generator=to_camel, populate_by_name=True
    )


# --- shared -----------------------------------------------------------------


class Fit(_Strict):
    intercept: float
    slope: float
    r: float
    r2: float


class TransitionFold(_Strict):
    test_transition: str
    n: int
    mae: float
    baseline_mae: float
    improvement: float


class Validation(_Strict):
    cv_improvement: float
    folds: list[TransitionFold]
    folds_beating_baseline: int


class SeasonFold(_Strict):
    test_season: str
    train_seasons: list[str]
    n: int
    mae: float
    baseline_mae: float
    improvement: float


class SeasonValidation(_Strict):
    cv_improvement: float
    folds: list[SeasonFold]
    folds_beating_baseline: int
    latest_season: SeasonFold | None = None


# --- historical / advanced (ingest) ----------------------------------------


class HistoricalSeasonsArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    record_count: int
    records: list[HistoricalPlayerSeason]


class IngestSourceBlock(_Strict):
    root: str
    origin: str


class AdvancedRowsArtifact(_Strict):
    generated_at: str
    source: IngestSourceBlock
    seasons: list[str]
    record_count: int
    records: list[AdvancedPlayerRow]


class IngestSeasonFiles(_Open):
    season: str
    files: list[Any] = Field(default_factory=list)


class IngestManifestArtifact(_Open):
    generated_at: str
    source: IngestSourceBlock
    seasons: list[IngestSeasonFiles]


# --- scores -----------------------------------------------------------------


class PositionWeights(_Strict):
    min_games: int
    metrics: dict[str, float]


class ScoreRow(_Strict):
    player_name: str
    team: str | None = None
    position: str
    season: str
    games: float | None = None
    fantasy_points: float | None = None
    fantasy_points_per_game: float | None = None
    production_score: float | None = None
    position_rank: int | None = None
    qualified: bool
    components: dict[str, float] | None = None
    note: str | None = None


class ScoresArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    scoring: str
    weights: dict[str, PositionWeights]
    scored_count: int
    unscored_count: int
    scores: list[ScoreRow]

    def qualified_scores(self) -> list[ScoreRow]:
        return [row for row in self.scores if row.qualified]


# --- projections ------------------------------------------------------------


class ProjectionRow(_Strict):
    player_name: str
    team: str | None = None
    production_score: float
    projected_fantasy_points_per_game: float
    projected_floor_per_game: float
    projected_ceiling_per_game: float
    projected_games: float | None = None
    projected_points: float
    projected_floor: float
    projected_ceiling: float


class BandFit(_Strict):
    spread_scale: float
    spread_exponent: float
    floor_z: float
    ceiling_z: float


class BandCoverage(_Strict):
    n: int
    below: float
    above: float
    coverage: float
    by_level: list[float]


class PositionProjections(_Strict):
    n: int
    fit: Fit | None = None
    validation: Validation | None = None
    band: BandFit
    band_coverage: BandCoverage | None = None
    trusted: bool
    projections: list[ProjectionRow]


class ProjectionsArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    min_observations: int
    floor_quantile: float
    ceiling_quantile: float
    assumed_games: int
    games_model: bool = False
    predictor: str
    source: str
    positions: dict[str, PositionProjections]


class PositionGamesModel(_Strict):
    n: int
    intercept: float
    slope: float
    folds: int
    cv_mae_games: float | None = None
    cv_mae_full_season: float | None = None
    absent_share: float | None = None
    trusted: bool


class GamesModelArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    full_season: int
    source: str
    positions: dict[str, PositionGamesModel]


# --- weights ----------------------------------------------------------------


class MetricValidation(_Strict):
    n: int
    r: float | None = None
    r2: float | None = None
    total_share: float | None = None
    validation: Validation | None = None
    trusted: bool


class PositionWeightValidation(_Strict):
    n: int
    metrics: dict[str, MetricValidation]
    weights: dict[str, float]
    current_weights: dict[str, float]


class WeightValidationArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    min_observations: int
    positions: dict[str, PositionWeightValidation]


# --- team profiles ----------------------------------------------------------

Tier = Literal["elite", "above average", "below average", "poor"]


class OlineProfile(_Strict):
    team: str
    season: str
    normalized_score: float
    pass_protection_score: float
    run_blocking_score: float
    rank: int
    tier: Tier
    inputs: dict[str, Any]
    notes: list[str]
    source: SourceStamp


class DlineProfile(_Strict):
    team: str
    season: str
    normalized_score: float
    pass_rush_score: float
    rank: int
    tier: Tier
    inputs: dict[str, Any]
    notes: list[str]
    source: SourceStamp


class OlineProfilesArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    weights: dict[str, float]
    profiles: list[OlineProfile]


class DlineProfilesArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    weights: dict[str, float]
    profiles: list[DlineProfile]


# --- correlations -----------------------------------------------------------


class SeasonCorrelation(_Strict):
    season: str
    n: int
    r: float | None = None


class Relationship(_Strict):
    description: str
    caveat: str | None = None
    n: int
    r: float | None = None
    r2: float | None = None
    slope: float | None = None
    intercept: float | None = None
    by_season: list[SeasonCorrelation] = Field(default_factory=list)
    validation: SeasonValidation | None = None
    trusted: bool


class CorrelationsArtifact(_Strict):
    generated_at: str
    seasons: list[str]
    min_observations: int
    relationships: dict[str, Relationship]
    weights: dict[str, dict[str, float]]


# --- promote match report ---------------------------------------------------


class MatchEntry(_Strict):
    player_name: str
    position: str
    team: str | None = None
    status: Literal["matched", "ambiguous", "unmatched"]
    player_id: str | None = None
    candidates: list[str]

    @model_validator(mode="after")
    def _player_id_follows_status(self) -> MatchEntry:
        if self.status == "unmatched" and self.player_id:
            raise ValueError(f"{self.player_name}: unmatched entry has playerId")
        if self.status != "unmatched" and not self.player_id:
            raise ValueError(f"{self.player_name}: {self.status} entry lacks playerId")
        return self


class PromoteMatchReportArtifact(_Strict):
    generated_at: str | None = None
    season: str
    sleeper_origin: Literal["cache", "network"]
    matched: int = Field(ge=0)
    ambiguous: int = Field(ge=0)
    unmatched: int = Field(ge=0)
    entries: list[MatchEntry]

    @model_validator(mode="after")
    def _counts_match_entries(self) -> PromoteMatchReportArtifact:
        for status in ("matched", "ambiguous", "unmatched"):
            actual = sum(1 for e in self.entries if e.status == status)
            if getattr(self, status) != actual:
                raise ValueError(
                    f"{status} count {getattr(self, status)} != {actual} entries"
                )
        return self


# --- team implied totals (nflverse game lines, #41) --------------------------


class TeamImpliedTotal(_Strict):
    team: str = Field(min_length=2)
    season: str
    games: int = Field(ge=1)
    avg_implied_total: float = Field(gt=0)
    week1_implied_total: float = Field(gt=0)


class ImpliedTotalsArtifact(_Strict):
    generated_at: str
    source: str
    source_url: str
    seasons: list[str]
    records: list[TeamImpliedTotal]


class WaiverSignal(_Strict):
    player_id: str
    sleeper_id: str
    name: str
    position: str
    team: str
    season_games: int
    recent_games: int
    opportunity_rank: int
    recent_opportunity_per_game: float
    prior_opportunity_per_game: float | None = None
    opportunity_delta: float | None = None
    recent_ppr_per_game: float
    season_ppr_per_game: float
    recent_target_share: float | None = None
    recent_wopr: float | None = None
    recent_snap_share: float | None = None
    prior_snap_share: float | None = None
    snap_share_delta: float | None = None
    recent_expected_ppr_per_game: float | None = None
    points_over_expected: float | None = None


class WaiverSignalsArtifact(_Strict):
    generated_at: str
    source: str
    season: str
    through_week: int
    window_weeks: int
    record_count: int
    records: list[WaiverSignal]


# --- registry ---------------------------------------------------------------

ARTIFACT_MODELS: dict[str, type[BaseModel]] = {
    "historical_player_seasons.json": HistoricalSeasonsArtifact,
    "historical_player_seasons_nflverse.json": HistoricalSeasonsArtifact,
    "advanced_player_rows.json": AdvancedRowsArtifact,
    "ingest_manifest.json": IngestManifestArtifact,
    "player_production_scores.json": ScoresArtifact,
    "point_projections.json": ProjectionsArtifact,
    "games_model.json": GamesModelArtifact,
    "production_weight_validation.json": WeightValidationArtifact,
    "team_oline_profiles.json": OlineProfilesArtifact,
    "team_dline_profiles.json": DlineProfilesArtifact,
    "correlations.json": CorrelationsArtifact,
    "app_promote_match_report.json": PromoteMatchReportArtifact,
    "team_implied_totals.json": ImpliedTotalsArtifact,
    "waiver_signals.json": WaiverSignalsArtifact,
}


class ArtifactValidationError(ValueError):
    """An artifact does not match its contract."""


def validate_artifact(name: str, payload: dict[str, Any]) -> BaseModel | None:
    """Validate `payload` against the contract for `name`.

    No-op for unregistered names.
    """
    model = ARTIFACT_MODELS.get(name)
    if model is None:
        return None
    try:
        return model.model_validate(payload)
    except Exception as error:  # pydantic.ValidationError
        raise ArtifactValidationError(
            f"{name} failed schema validation:\n{error}"
        ) from error


__all__ = [
    "ARTIFACT_MODELS",
    "ArtifactValidationError",
    "validate_artifact",
]


# --- ingest schema contract (`ingest/schema_reports.json`, committed) -------


class ReportVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    header: list[str]
    columns: dict[str, int]


class RowBounds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: int
    max: int


class ReportSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    kind: Literal["statistics", "advanced"]
    token: str
    required: bool
    rows: RowBounds
    versions: list[ReportVersion] = Field(min_length=1)


class SchemaBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    POSITION_BY_TOKEN: dict[str, str]
    REPORTS: list[ReportSpec]
