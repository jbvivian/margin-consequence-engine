"""Pydantic data contracts mirroring the Supabase schema (supabase/migrations).

Design rules:
- Every model sets `extra="forbid"` — an unexpected field is a bug, not
  something to silently accept (BUILD_SEQUENCE.md Phase 2 DoD: "bad/missing
  fields fail validation").
- Money, prices, weights, and thresholds use Decimal, not float — this is
  ledger and pricing data.
- `*Read` models mirror a full database row (id/created_at required,
  populated by the DB). `*Create` models are insert payloads for tables the
  backend actually writes to in later phases — id/created_at are
  server-generated and therefore absent.
- Reference/seed-only tables (regions, crops, drivers, ledgers, ...) get only
  a Read model: nothing in the build sequence writes to them programmatically
  before the (out-of-scope) admin tooling exists; seed SQL owns them.
- CHECK constraints enforced in SQL are mirrored here with `model_validator`.
  A few validators go slightly stricter than the raw SQL CHECK where the
  guardrails document a firm intent the DB left permissive on purpose (noted
  inline) — that gap is deliberate, not a mismatch to "fix" in the DB.
- price_observations is immutable at the DB level (Guardrail 2.3, enforced by
  trigger). PriceObservationRead is `frozen=True` to mirror that in Python.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.enums import (
    ConfidenceLevel,
    ConsequenceType,
    ConversionMethod,
    CostClass,
    Direction,
    DriverCategory,
    LedgerLineCategory,
    LineType,
    MetricType,
    RotationPosture,
    SeriesType,
    SourceAuditType,
    Unit,
    UrgencyStatus,
)


class ORMModel(BaseModel):
    """Base for all Read models: DB rows, strictly typed."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class CreateModel(BaseModel):
    """Base for all Create models: insert payloads, strictly typed."""

    model_config = ConfigDict(extra="forbid")


# =============================================================================
# 01_core_schema.sql
# =============================================================================


class RegionRead(ORMModel):
    id: UUID
    name: str
    state: str
    productivity_tier: str
    description: Optional[str] = None
    created_at: datetime


class CropRead(ORMModel):
    id: UUID
    name: str
    code: str
    created_at: datetime


class CropYearRead(ORMModel):
    id: UUID
    year: int
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    created_at: datetime

    @model_validator(mode="after")
    def _end_after_start(self) -> "CropYearRead":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date")
        return self


class RotationSystemRead(ORMModel):
    id: UUID
    region_id: UUID
    name: str
    description: Optional[str] = None
    created_at: datetime


class RotationCropMemberRead(ORMModel):
    id: UUID
    rotation_id: UUID
    crop_id: UUID
    weight: Decimal = Field(ge=0, le=1)
    created_at: datetime


class RotationThresholdRead(ORMModel):
    id: UUID
    rotation_id: UUID
    crop_year_id: Optional[UUID] = None
    threshold_type: str
    value: Decimal
    source: str
    confidence: ConfidenceLevel
    created_at: datetime


class CropCriticalStageRead(ORMModel):
    """A crop's yield-critical growth-stage month (12_structured_driver_timing).
    Data-driven timing for the materiality gate (replaces the former hardcoded
    CRITICAL_STAGE_MONTHS constant).
    """

    id: UUID
    crop_id: UUID
    region_id: UUID
    crop_year_id: UUID
    stage_name: str
    month: int = Field(ge=1, le=12)
    source: str
    confidence: ConfidenceLevel
    created_at: datetime


# =============================================================================
# 02_ledger_schema.sql (+ 08_ledger_metric_flags.sql: include_in_metrics)
# =============================================================================


class EnterpriseLedgerRead(ORMModel):
    id: UUID
    crop_id: UUID
    region_id: UUID
    crop_year_id: UUID
    name: Optional[str] = None
    source: Optional[str] = None
    confidence: ConfidenceLevel
    created_at: datetime


class EnterpriseLedgerLineRead(ORMModel):
    id: UUID
    ledger_id: UUID
    line_type: LineType
    category: LedgerLineCategory
    cost_class: Optional[CostClass] = None
    unit: Optional[str] = None
    quantity: Optional[Decimal] = None
    price: Optional[Decimal] = None
    amount_per_acre: Decimal
    driver_id: Optional[UUID] = None
    conversion_multiplier_id: Optional[UUID] = None
    include_in_metrics: bool = True
    notes: Optional[str] = None
    created_at: datetime

    @model_validator(mode="after")
    def _cost_class_matches_line_type(self) -> "EnterpriseLedgerLineRead":
        # Stricter than the raw SQL CHECK (which only validates cost_class's
        # own value set, not its relationship to line_type). Ledger Math
        # (ARCHITECTURE_GUARDRAILS.md) requires every cost line to carry a
        # cost_class to be aggregated into operating/total/capital-base, and
        # a revenue line to carry none.
        if self.line_type is LineType.REVENUE and self.cost_class is not None:
            raise ValueError("revenue lines must not have a cost_class")
        if self.line_type is LineType.COST and self.cost_class is None:
            raise ValueError("cost lines must have a cost_class")
        return self


class LedgerAssumptionRead(ORMModel):
    id: UUID
    ledger_id: UUID
    assumption_type: str
    value: Decimal
    unit: Unit
    source: str
    confidence: ConfidenceLevel
    created_at: datetime


# =============================================================================
# 03_driver_schema.sql
# =============================================================================


class DriverRead(ORMModel):
    id: UUID
    name: str
    category: DriverCategory
    affects_corn: bool = True
    affects_soy: bool = True
    description: Optional[str] = None
    created_at: datetime


class DriverMetadataRead(ORMModel):
    id: UUID
    driver_id: UUID
    affected_ledger_lines: Optional[list[str]] = None
    signal_frequency: Optional[str] = None
    impact_realization_lag_days: Optional[int] = None
    decision_window: Optional[str] = None
    timing_relevance: Optional[str] = None
    elasticity_before_lockin: Optional[str] = None
    elasticity_after_lockin: Optional[str] = None
    confirmation_metrics: Optional[list] = None
    countervailing_checks: Optional[list] = None
    normalization_method: Optional[str] = None
    materiality_threshold: Optional[Decimal] = None
    materiality_threshold_unit: Optional[Unit] = None
    default_materiality: Optional[str] = None
    is_production_risk: bool = False
    default_urgency: Optional[UrgencyStatus] = None
    source_confidence_required: Optional[str] = None
    created_at: datetime


class ConversionMultiplierRead(ORMModel):
    # M7: the Rule of the Conversion Table requires every operational record to
    # carry driver, crop, region, ledger line, and crop year — enforced NOT NULL
    # at the DB (migration 13) and required here so an under-specified record
    # can never produce a crop-specific dollar figure.
    id: UUID
    driver_id: UUID
    crop_id: UUID
    region_id: UUID
    ledger_line_category: str
    unit_from: Unit
    unit_to: Unit
    multiplier: Optional[Decimal] = None
    method: Optional[ConversionMethod] = None
    formula: Optional[str] = None
    application_rate: Optional[Decimal] = None
    application_rate_unit: Optional[Unit] = None
    source: str
    crop_year_id: UUID
    confidence: ConfidenceLevel
    created_at: datetime

    @model_validator(mode="after")
    def _has_multiplier_or_formula(self) -> "ConversionMultiplierRead":
        # Mirrors the SQL CHECK: a conversion record must carry a way to
        # convert (Rule of the Conversion Table, Guardrail 2.8).
        if self.multiplier is None and self.formula is None:
            raise ValueError("conversion record needs a multiplier or a formula")
        return self


# =============================================================================
# 04_time_series_schema.sql
# =============================================================================


class PriceSeriesRead(ORMModel):
    id: UUID
    name: str
    series_type: SeriesType
    unit: Unit
    source: str
    frequency: Optional[str] = None
    crop_id: Optional[UUID] = None
    region_id: Optional[UUID] = None
    description: Optional[str] = None
    created_at: datetime


class PriceObservationRead(ORMModel):
    """Immutable once written (Guardrail 2.3, enforced by DB trigger).
    frozen=True mirrors that at the Python layer too.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)

    id: UUID
    series_id: UUID
    obs_date: date
    value: Decimal
    unit: Unit
    source_url: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.CONFIRMED
    is_seed: bool = False
    created_at: datetime


class PriceObservationCreate(CreateModel):
    series_id: UUID
    obs_date: date
    value: Decimal
    unit: Unit
    source_url: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.CONFIRMED
    is_seed: bool = False


class PriceDerivedMetricRead(ORMModel):
    id: UUID
    series_id: UUID
    metric_date: date
    metric_type: MetricType
    value: Decimal
    method: Optional[str] = None
    inputs: Optional[dict] = None
    confidence: ConfidenceLevel = ConfidenceLevel.NORMALIZED_ESTIMATE
    calculated_at: datetime


class PriceDerivedMetricCreate(CreateModel):
    series_id: UUID
    metric_date: date
    metric_type: MetricType
    value: Decimal
    method: Optional[str] = None
    inputs: Optional[dict] = None
    confidence: ConfidenceLevel = ConfidenceLevel.NORMALIZED_ESTIMATE


# =============================================================================
# 05_event_schema.sql
# =============================================================================


class SourceEventRead(ORMModel):
    id: UUID
    event_type: str
    headline: str
    description: Optional[str] = None
    source_url: Optional[str] = None
    event_date: date
    driver_id: Optional[UUID] = None
    confidence: ConfidenceLevel = ConfidenceLevel.MANUAL
    is_seed: bool = False
    created_at: datetime


class SourceEventCreate(CreateModel):
    event_type: str
    headline: str
    description: Optional[str] = None
    source_url: Optional[str] = None
    event_date: date
    driver_id: Optional[UUID] = None
    confidence: ConfidenceLevel = ConfidenceLevel.MANUAL
    is_seed: bool = False


class EventDriverImpactRead(ORMModel):
    id: UUID
    event_id: UUID
    driver_id: UUID
    direction: Direction
    magnitude: Optional[Decimal] = None
    magnitude_unit: Optional[str] = None
    is_directional_only: bool = False
    confidence: ConfidenceLevel
    created_at: datetime


class EventDriverImpactCreate(CreateModel):
    """One row per (event_id, driver_id) — the DB unique constraint is the
    real enforcement of "processed once" (Guardrail 2.7); this model just
    carries the payload.
    """

    event_id: UUID
    driver_id: UUID
    direction: Direction
    # H2: magnitude is an unsigned SIZE; direction is the only sign carrier.
    magnitude: Optional[Decimal] = Field(default=None, ge=0)
    magnitude_unit: Optional[str] = None
    is_directional_only: bool = False
    confidence: ConfidenceLevel


class CropDriverImpactVectorRead(ORMModel):
    id: UUID
    event_id: UUID
    event_driver_impact_id: UUID
    crop_id: UUID
    driver_id: UUID
    direction: Direction
    normalized_impact: Optional[Decimal] = None
    normalized_unit: Unit = Unit.USD_PER_ACRE
    is_directional_only: bool = False
    conversion_multiplier_id: Optional[UUID] = None
    confidence: ConfidenceLevel
    created_at: datetime

    @model_validator(mode="after")
    def _no_fake_precision(self) -> "CropDriverImpactVectorRead":
        # Mirrors the SQL CHECK: a dollar impact requires a conversion record
        # (Guardrail 2.9 — no invented precision).
        if self.normalized_impact is not None and self.conversion_multiplier_id is None:
            raise ValueError("normalized_impact requires a conversion_multiplier_id")
        return self


class CropDriverImpactVectorCreate(CreateModel):
    event_id: UUID
    event_driver_impact_id: UUID
    crop_id: UUID
    driver_id: UUID
    direction: Direction
    normalized_impact: Optional[Decimal] = None
    normalized_unit: Unit = Unit.USD_PER_ACRE
    is_directional_only: bool = False
    conversion_multiplier_id: Optional[UUID] = None
    confidence: ConfidenceLevel

    @model_validator(mode="after")
    def _no_fake_precision(self) -> "CropDriverImpactVectorCreate":
        if self.normalized_impact is not None and self.conversion_multiplier_id is None:
            raise ValueError("normalized_impact requires a conversion_multiplier_id")
        return self


class ConsequenceMapRead(ORMModel):
    id: UUID
    event_id: UUID
    crop_id: Optional[UUID] = None
    consequence_type: ConsequenceType
    direction: Optional[str] = None
    severity: Optional[str] = None
    time_horizon: Optional[str] = None
    confidence: ConfidenceLevel
    structured_output: dict
    evidence: Optional[dict] = None
    assumptions: Optional[dict] = None
    alternative_explanations: Optional[dict] = None
    recommended_action: Optional[str] = None
    generated_at: datetime


class ConsequenceMapCreate(CreateModel):
    event_id: UUID
    crop_id: Optional[UUID] = None
    consequence_type: ConsequenceType
    direction: Optional[str] = None
    severity: Optional[str] = None
    time_horizon: Optional[str] = None
    confidence: ConfidenceLevel
    structured_output: dict
    evidence: Optional[dict] = None
    assumptions: Optional[dict] = None
    alternative_explanations: Optional[dict] = None
    recommended_action: Optional[str] = None


# =============================================================================
# 06_snapshot_schema.sql
# =============================================================================


class CropMarginSnapshotRead(ORMModel):
    id: UUID
    crop_id: UUID
    region_id: UUID
    crop_year_id: UUID
    rotation_id: Optional[UUID] = None
    snapshot_date: date
    expected_yield: Optional[Decimal] = None
    smoothed_price: Optional[Decimal] = None
    expected_revenue_per_acre: Optional[Decimal] = None
    operating_cost_per_acre: Optional[Decimal] = None
    operating_capital_base: Optional[Decimal] = None
    total_cost_per_acre: Optional[Decimal] = None
    expected_return_per_acre: Optional[Decimal] = None
    margin_buffer: Optional[Decimal] = None
    pivot_distance: Optional[Decimal] = None
    return_on_operating_capital: Optional[Decimal] = None
    urgency_status: Optional[UrgencyStatus] = None
    confidence: ConfidenceLevel = ConfidenceLevel.SEEDED
    calculated_at: datetime


class CropMarginSnapshotCreate(CreateModel):
    """Written by the deterministic engine (Phase 3), never by the UI
    (Guardrail 8: the frontend only reads snapshots).
    """

    crop_id: UUID
    region_id: UUID
    crop_year_id: UUID
    rotation_id: Optional[UUID] = None
    snapshot_date: date
    expected_yield: Optional[Decimal] = None
    smoothed_price: Optional[Decimal] = None
    expected_revenue_per_acre: Optional[Decimal] = None
    operating_cost_per_acre: Optional[Decimal] = None
    operating_capital_base: Optional[Decimal] = None
    total_cost_per_acre: Optional[Decimal] = None
    expected_return_per_acre: Optional[Decimal] = None
    margin_buffer: Optional[Decimal] = None
    pivot_distance: Optional[Decimal] = None
    return_on_operating_capital: Optional[Decimal] = None
    urgency_status: Optional[UrgencyStatus] = None
    confidence: ConfidenceLevel = ConfidenceLevel.SEEDED


class RotationMarginSnapshotRead(ORMModel):
    id: UUID
    rotation_id: UUID
    crop_year_id: UUID
    snapshot_date: date
    corn_return_per_acre: Optional[Decimal] = None
    soy_return_per_acre: Optional[Decimal] = None
    raw_return_spread: Optional[Decimal] = None
    corn_roi: Optional[Decimal] = None
    soy_roi: Optional[Decimal] = None
    roi_spread: Optional[Decimal] = None
    margin_buffer_spread: Optional[Decimal] = None
    rotation_materiality_delta: Optional[Decimal] = None
    rotation_posture: Optional[RotationPosture] = None
    risk_adjusted_rotation_posture: Optional[str] = None
    soy_corn_price_ratio: Optional[Decimal] = None
    ratio_divergence_flag: Optional[bool] = None
    summary_status: Optional[str] = None
    calculated_at: datetime


class RotationMarginSnapshotCreate(CreateModel):
    rotation_id: UUID
    crop_year_id: UUID
    snapshot_date: date
    corn_return_per_acre: Optional[Decimal] = None
    soy_return_per_acre: Optional[Decimal] = None
    raw_return_spread: Optional[Decimal] = None
    corn_roi: Optional[Decimal] = None
    soy_roi: Optional[Decimal] = None
    roi_spread: Optional[Decimal] = None
    margin_buffer_spread: Optional[Decimal] = None
    rotation_materiality_delta: Optional[Decimal] = None
    rotation_posture: Optional[RotationPosture] = None
    risk_adjusted_rotation_posture: Optional[str] = None
    soy_corn_price_ratio: Optional[Decimal] = None
    ratio_divergence_flag: Optional[bool] = None
    summary_status: Optional[str] = None


# =============================================================================
# 07_briefing_schema.sql
# =============================================================================


class WeeklyBriefRead(ORMModel):
    id: UUID
    rotation_id: Optional[UUID] = None
    crop_year_id: Optional[UUID] = None
    week_start: date
    executive_summary: Optional[str] = None
    corn_section: Optional[str] = None
    soy_section: Optional[str] = None
    rotation_section: Optional[str] = None
    top_signals: Optional[list] = None
    countervailing_section: Optional[str] = None
    watch_next_section: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.SEEDED
    # Provenance (migration 15) — null until prose is generated. Mirrors the
    # narrative_explanations triple: which model, which prompt template, and a
    # hash of the frozen BriefInput the prose explains (staleness signal).
    model_id: Optional[str] = None
    prompt_version: Optional[str] = None
    input_hash: Optional[str] = None
    generated_at: datetime


class WeeklyBriefCreate(CreateModel):
    rotation_id: Optional[UUID] = None
    crop_year_id: Optional[UUID] = None
    week_start: date
    executive_summary: Optional[str] = None
    corn_section: Optional[str] = None
    soy_section: Optional[str] = None
    rotation_section: Optional[str] = None
    top_signals: Optional[list] = None
    countervailing_section: Optional[str] = None
    watch_next_section: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.SEEDED
    model_id: Optional[str] = None
    prompt_version: Optional[str] = None
    input_hash: Optional[str] = None


class SourceAuditTrailRead(ORMModel):
    id: UUID
    brief_id: Optional[UUID] = None
    event_id: Optional[UUID] = None
    snapshot_id: Optional[UUID] = None
    source_type: SourceAuditType
    source_url: Optional[str] = None
    used_for: Optional[str] = None
    confidence: Optional[ConfidenceLevel] = None
    created_at: datetime


class SourceAuditTrailCreate(CreateModel):
    brief_id: Optional[UUID] = None
    event_id: Optional[UUID] = None
    snapshot_id: Optional[UUID] = None
    source_type: SourceAuditType
    source_url: Optional[str] = None
    used_for: Optional[str] = None
    confidence: Optional[ConfidenceLevel] = None


# =============================================================================
# 14_narrative_explanations.sql (Phase 8 — Narrative & RAG layer)
# =============================================================================


class NarrativeExplanationRead(ORMModel):
    """LLM-generated narration of one consequence map. Deliberately carries
    NO deterministic fields (urgency/severity/direction/dollars) — those live
    solely on consequence_maps (Guardrail 2.11); this row is prose plus
    provenance."""

    id: UUID
    consequence_map_id: UUID
    explanation: str
    why_it_matters: str
    what_could_offset_it: str
    what_to_watch_next: str
    confidence_caveats: str
    model_id: str
    prompt_version: str
    input_hash: str
    generated_at: datetime


class NarrativeExplanationCreate(CreateModel):
    consequence_map_id: UUID
    explanation: str
    why_it_matters: str
    what_could_offset_it: str
    what_to_watch_next: str
    confidence_caveats: str
    model_id: str
    prompt_version: str
    input_hash: str
