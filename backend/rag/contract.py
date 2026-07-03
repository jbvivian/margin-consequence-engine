"""P8-01: the consequence-map -> LLM input/output contract.

This module IS the Guardrail 2.11 boundary, expressed as types:

- NarrativeInput is everything the LLM is allowed to see — the structured
  facts the deterministic pipeline already decided (source event, driver
  classification, impact vectors, normalized impacts, gates, countervailing
  checks, evidence, caveats). Frozen: the narrative layer cannot mutate a
  fact on its way to the prompt.

- NarrativeOutput is everything the LLM is allowed to say — the five
  plain-English fields Guardrail 2.11 names, all `str`, nothing else.
  `extra="forbid"` means a response carrying an `urgency`, `severity`, or
  dollar field fails validation outright instead of being quietly accepted.
  Combined with the narrative_explanations table having no such columns
  (migration 14), there is no path — accidental or prompted — for generated
  text to become a deterministic value.

- input_hash() fingerprints the exact NarrativeInput a narrative was
  generated from. Stored alongside the narrative; if the map's current
  inputs hash differently, the narrative is stale and must be regenerated,
  never edited (same spirit as the append-only observation rule).
"""

import hashlib
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EventContext(_Frozen):
    headline: str
    description: Optional[str] = None
    source_url: Optional[str] = None
    event_date: str  # ISO date
    event_type: str
    confidence: str


class DeterministicClassification(_Frozen):
    """The already-decided fields the LLM explains but may never alter
    (Guardrail 2.10): these come straight off the consequence_maps row."""

    consequence_type: str
    direction: Optional[str] = None
    severity: Optional[str] = None      # deterministic urgency status
    time_horizon: Optional[str] = None
    confidence: str
    recommended_action: Optional[str] = None


class CropImpactDetail(_Frozen):
    """Per-crop map detail (consequence_maps.crop_id set)."""

    crop: str
    signal_direction: str
    magnitude: Optional[str] = None          # native-unit size, as stored (string Decimal)
    magnitude_unit: Optional[str] = None
    margin_direction: str
    normalized_impact_usd_per_acre: Optional[str] = None  # None = directional only
    is_directional_only: bool
    normalization_reason: str
    urgency_reasons: list[str]


class RotationRollupDetail(_Frozen):
    """Rotation-level rollup detail (consequence_maps.crop_id NULL) — a
    comparison of this one event's two crop vectors, not a rotation
    snapshot."""

    rotation_effect: str  # 'toward_corn' | 'toward_soy' | 'neutral'
    corn_direction: str
    corn_urgency: str
    soy_direction: str
    soy_urgency: str


class CountervailingCheckInput(_Frozen):
    description: str
    state: str  # 'unevaluated' | 'supports' | 'refutes'
    evidence: Optional[str] = None


class TimingContext(_Frozen):
    impact_realization_lag_days: Optional[int] = None
    decision_window: Optional[str] = None
    timing_relevance: Optional[str] = None


class NarrativeInput(_Frozen):
    """The complete, structured input for one narrative. Exactly one of
    crop_detail / rotation_detail is set, mirroring the crop_id NULL
    convention on consequence_maps."""

    consequence_map_id: str  # str (not UUID) so model_dump_json is directly hashable
    event: EventContext
    driver_name: str
    driver_category: str
    classification: DeterministicClassification
    crop_detail: Optional[CropImpactDetail] = None
    rotation_detail: Optional[RotationRollupDetail] = None
    timing: TimingContext
    countervailing_checks: list[CountervailingCheckInput]
    confirmation_metrics: list[str]
    conversion_multiplier_id: Optional[str] = None  # audit pointer, when a $/acre figure exists

    @model_validator(mode="after")
    def _exactly_one_detail(self) -> "NarrativeInput":
        if (self.crop_detail is None) == (self.rotation_detail is None):
            raise ValueError(
                "exactly one of crop_detail / rotation_detail must be set "
                "(crop map vs rotation-level rollup)"
            )
        return self


class NarrativeOutput(BaseModel):
    """The five plain-English outputs Guardrail 2.11 names — and nothing
    else. All fields are prose. There is deliberately no field an urgency
    status, dollar figure, or posture could occupy; a model response that
    tries to add one fails `extra="forbid"` validation and is discarded."""

    model_config = ConfigDict(extra="forbid")

    explanation: str = Field(
        description="What happened, restating only the structured facts provided."
    )
    why_it_matters: str = Field(
        description="Why this matters for the operation's margin posture, grounded in the provided classification."
    )
    what_could_offset_it: str = Field(
        description="What could offset or weaken the signal, drawn from the countervailing checks provided."
    )
    what_to_watch_next: str = Field(
        description="What to watch next, drawn from the confirmation metrics and timing context provided."
    )
    confidence_caveats: str = Field(
        description="Honest caveats: confidence level, directional-only status, unevaluated checks, data-quality limits."
    )


def input_hash(narrative_input: NarrativeInput) -> str:
    """sha256 of the canonical JSON serialization. Pydantic serializes in
    model-declaration order, so identical inputs always hash identically."""
    return hashlib.sha256(narrative_input.model_dump_json().encode("utf-8")).hexdigest()
