"""P9-01: the structured-outputs -> weekly-brief input/output contract.

This is the SECOND (and last) Guardrail 2.11 boundary in the system, and it is
deliberately identical in spirit to Phase 8's contract.py:

- BriefInput is everything the LLM may see when writing a weekly brief: the
  deterministic facts the pipeline already decided — rotation posture and
  spreads (from the rotation snapshot), per-crop margin figures (from the crop
  snapshots), the week's already-classified signals (consequence maps, with
  their Phase 8 narratives riding along), countervailing checks, and watch
  items. Frozen: the brief layer cannot mutate a fact on its way to the prompt.
  Nothing here is recomputed — it is restructured from what is persisted.

- BriefOutput is everything the LLM may say: six plain-English prose sections,
  all `str`, nothing else. `extra="forbid"` means a response that tries to emit
  a posture label, dollar figure, urgency status, or its own "top signals"
  fails validation and is discarded. The brief's top_signals and confidence
  label are NOT in this output — they are decided deterministically before the
  model is called (which signals matter, and how trustworthy the figures are,
  are engine judgments, not prose). The engine is deterministic before it is
  articulate.

- brief_input_hash() fingerprints the exact BriefInput a brief was generated
  from. Stored on the weekly_briefs row (migration 15); a differing fresh hash
  means the underlying deterministic facts moved and the brief is stale — it is
  regenerated (replace), never edited.
"""

import hashlib
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RotationPostureFacts(_Frozen):
    """From the latest rotation_margin_snapshot as of the brief week — the
    already-decided rotation posture and the spreads behind it. Every figure is
    a string of the stored Decimal; the LLM restates, never recomputes."""

    snapshot_date: str
    rotation_posture: Optional[str] = None
    risk_adjusted_rotation_posture: Optional[str] = None
    raw_return_spread: Optional[str] = None            # corn - soy, $/acre
    roi_spread: Optional[str] = None
    margin_buffer_spread: Optional[str] = None
    soy_corn_price_ratio: Optional[str] = None
    ratio_divergence_flag: Optional[bool] = None
    summary_status: Optional[str] = None               # the engine's own trace string


class CropMarginFacts(_Frozen):
    """From the latest crop_margin_snapshot as of the brief week."""

    crop: str
    snapshot_date: str
    confidence: str
    expected_yield: Optional[str] = None
    smoothed_price: Optional[str] = None
    expected_revenue_per_acre: Optional[str] = None
    operating_cost_per_acre: Optional[str] = None
    expected_return_per_acre: Optional[str] = None
    margin_buffer: Optional[str] = None
    return_on_operating_capital: Optional[str] = None
    urgency_status: Optional[str] = None


class SignalFacts(_Frozen):
    """One consequence map that landed in the brief week — its finished,
    already-classified facts, plus the Phase 8 narrative if one exists (so the
    brief can compress existing prose rather than re-derive it). crop=None is
    the rotation-level rollup."""

    consequence_map_id: str
    crop: Optional[str] = None
    headline: str
    driver_name: str
    consequence_type: str
    direction: Optional[str] = None
    severity: Optional[str] = None                     # deterministic urgency status
    confidence: str
    normalized_impact_usd_per_acre: Optional[str] = None
    is_directional_only: bool
    recommended_action: Optional[str] = None
    event_date: str
    source_url: Optional[str] = None
    narrative_explanation: Optional[str] = None
    narrative_why_it_matters: Optional[str] = None


class CountervailingFacts(_Frozen):
    """A countervailing check from one of the week's signals. 'unevaluated'
    checks are open questions, never facts in either direction."""

    signal_headline: str
    description: str
    state: str                                         # 'unevaluated' | 'supports' | 'refutes'
    evidence: Optional[str] = None


class WatchItem(_Frozen):
    """A confirmation metric / timing cue to watch, tied to the signal it
    belongs to."""

    signal_headline: str
    metric: str


class BriefInput(_Frozen):
    """The complete, structured input for one weekly brief. All facts are
    already-decided deterministic outputs — the LLM turns them into prose and
    may not alter a single one."""

    rotation_id: str
    crop_year: int
    week_start: str
    rotation_posture: RotationPostureFacts
    corn: Optional[CropMarginFacts] = None
    soy: Optional[CropMarginFacts] = None
    top_signals: list[SignalFacts]
    countervailing: list[CountervailingFacts]
    watch_items: list[WatchItem]
    confidence_label: str                              # deterministic overall confidence


class BriefOutput(BaseModel):
    """The six plain-English sections a weekly brief comprises — and nothing
    else. All fields are prose. There is deliberately no field a posture,
    dollar figure, urgency status, or "top signals" list could occupy; a model
    response that adds one fails `extra="forbid"` and is discarded. top_signals
    and the confidence label are set deterministically, not by the model."""

    model_config = ConfigDict(extra="forbid")

    executive_summary: str = Field(
        description="A few sentences: the rotation's margin posture this week, restating only the provided facts."
    )
    corn_section: str = Field(
        description="Corn margin picture and the corn-relevant signals, grounded in the provided corn facts."
    )
    soy_section: str = Field(
        description="Soybean margin picture and the soy-relevant signals, grounded in the provided soy facts."
    )
    rotation_section: str = Field(
        description="What the corn-vs-soy comparison implies for rotation posture, from the provided rotation facts."
    )
    countervailing_section: str = Field(
        description="What could offset the week's signals, drawn only from the provided countervailing checks; unevaluated checks stay open questions."
    )
    watch_next_section: str = Field(
        description="What to watch next, drawn from the provided watch items and timing context."
    )


def brief_input_hash(brief_input: BriefInput) -> str:
    """sha256 of the canonical JSON serialization. Pydantic serializes in
    model-declaration order, so identical inputs always hash identically."""
    return hashlib.sha256(brief_input.model_dump_json().encode("utf-8")).hexdigest()
