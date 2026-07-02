"""P7-07: assembling the structured consequence map.

A consequence map is the finished, structured interpretation object Phase 8's
LLM layer will eventually narrate (Guardrail 2.11: the LLM explains a
structured result, it does not produce one). Everything here is deterministic
classification and templating off data event_processor.py already computed —
no new judgment calls, no narrative language, no LLM.

Two maps per processed event, per crop (crop_id set) — mirroring the split
already established for crop_driver_impact_vectors — plus ONE rotation-level
rollup (crop_id NULL, per the migration comment: "null = rotation-level"),
comparing the two crops' vectors from THIS event alone. The rollup is
deliberately NOT a re-run of engine.compute_rotation(): that requires full
ledger context (both crops' total economics, seeded neutral bands) that event
processing neither has nor needs — the rollup only characterizes what THIS
one shared event implies, leaving "what does the whole rotation look like
today" to the separate, already-existing snapshot pipeline.
"""

from typing import Optional

from backend.countervailing import CountervailingCheck
from backend.enums import ConfidenceLevel, ConsequenceType, Direction, UrgencyStatus
from backend.materiality import UrgencyAssessment
from backend.normalization import NormalizationResult
from backend.schemas import ConsequenceMapCreate, DriverRead, EventDriverImpactRead, SourceEventRead

_URGENCY_RANK = {UrgencyStatus.HIGH: 3, UrgencyStatus.MEDIUM: 2, UrgencyStatus.LOW: 1, UrgencyStatus.NONE: 0}

# Deterministic, explicit — never inferred from free text. Every (category,
# driver name) combination in the seeded driver set is covered; a new driver
# without an entry here fails loudly (KeyError) rather than silently
# defaulting to a plausible-sounding guess.
_CONSEQUENCE_TYPE_BY_DRIVER: dict[str, ConsequenceType] = {
    "fertilizer": ConsequenceType.INPUT_COST_PRESSURE,
    "fuel_diesel": ConsequenceType.INPUT_COST_PRESSURE,
    "seed": ConsequenceType.INPUT_COST_PRESSURE,
    "chemicals": ConsequenceType.INPUT_COST_PRESSURE,
    "land_rent": ConsequenceType.INPUT_COST_PRESSURE,
    "machinery_repairs": ConsequenceType.INPUT_COST_PRESSURE,
    "interest_working_capital": ConsequenceType.WORKING_CAPITAL_PRESSURE,
    "weather_yield": ConsequenceType.YIELD_RISK,
    "basis": ConsequenceType.BASIS_MOVEMENT,
    "river_logistics": ConsequenceType.LOGISTICS_DISRUPTION,
    "trade_exports": ConsequenceType.DEMAND_SHIFT,
    "ethanol_biofuels": ConsequenceType.DEMAND_SHIFT,
    "output_price": ConsequenceType.REVENUE_RISK,
    "crop_insurance_policy": ConsequenceType.POLICY_EXPOSURE,
}


def consequence_type_for_driver(driver: DriverRead) -> ConsequenceType:
    try:
        return _CONSEQUENCE_TYPE_BY_DRIVER[driver.name]
    except KeyError:
        raise KeyError(
            f"driver {driver.name!r} has no consequence_type mapping — "
            "add one to _CONSEQUENCE_TYPE_BY_DRIVER rather than guessing"
        ) from None


def time_horizon_for_lag(lag_days: Optional[int]) -> str:
    """Deterministic bucketing off driver_metadata.impact_realization_lag_days
    — a stored number, never inferred from prose."""
    if lag_days is None:
        return "unspecified"
    if lag_days <= 7:
        return "immediate"
    if lag_days <= 30:
        return "short-term"
    if lag_days <= 90:
        return "medium-term"
    return "long-term"


def recommended_action_for_urgency(urgency: UrgencyStatus, affected: bool) -> str:
    """A terse, templated operational directive — NOT narrative explanation
    (Guardrail 2.11: 'why it matters', 'what could offset it' is Phase 8's
    LLM job, working FROM this structured field, never replacing it)."""
    if not affected:
        return "No action — not exposed to this driver."
    return {
        UrgencyStatus.HIGH: "Review immediately — exceeds the seeded materiality threshold.",
        UrgencyStatus.MEDIUM: "Monitor for confirmation — material context present, below High threshold.",
        UrgencyStatus.LOW: "No immediate action — informational.",
        UrgencyStatus.NONE: "No action — no measurable exposure.",
    }[urgency]


def build_crop_consequence_map(
    event: SourceEventRead,
    impact: EventDriverImpactRead,
    driver: DriverRead,
    metadata,  # DriverMetadataRead | None — typed loosely to avoid a circular import with event_processor
    crop_id,   # UUID
    crop_code: str,
    vector,  # CropDriverImpactVectorRead — typed loosely to avoid a circular import with event_processor
    normalization: NormalizationResult,
    urgency: UrgencyAssessment,
    countervailing_checks: list[CountervailingCheck],
) -> ConsequenceMapCreate:
    affected = vector.direction is not Direction.NEUTRAL or vector.confidence is ConfidenceLevel.MANUAL
    # A structurally not-affected vector (confidence=High, e.g. ethanol/soy)
    # is real information, not a gap — still gets a full map, just marked
    # not-affected in the recommended action.
    if vector.direction is Direction.NEUTRAL and vector.confidence is ConfidenceLevel.HIGH:
        affected = False

    structured_output = {
        "event": {"id": str(event.id), "headline": event.headline, "event_date": event.event_date.isoformat()},
        "driver": {"name": driver.name, "category": driver.category.value},
        "crop": crop_code,
        "impact": {
            "signal_direction": impact.direction.value,
            "magnitude": str(impact.magnitude) if impact.magnitude is not None else None,
            "magnitude_unit": impact.magnitude_unit,
            "margin_direction": vector.direction.value,
            "normalized_impact_usd_per_acre": str(vector.normalized_impact) if vector.normalized_impact is not None else None,
            "is_directional_only": vector.is_directional_only,
        },
        "urgency": {"status": urgency.status.value, "reasons": list(urgency.reasons)},
        "normalization_reason": normalization.reason,
    }

    lag_days = metadata.impact_realization_lag_days if metadata else None
    confirmation_metrics = metadata.confirmation_metrics if metadata else None

    return ConsequenceMapCreate(
        event_id=event.id,
        crop_id=crop_id,
        consequence_type=consequence_type_for_driver(driver),
        direction=vector.direction.value,
        severity=urgency.status.value,
        time_horizon=time_horizon_for_lag(lag_days),
        confidence=vector.confidence,
        structured_output=structured_output,
        evidence={"confirmation_metrics": confirmation_metrics or []},
        assumptions={"conversion_multiplier_id": str(vector.conversion_multiplier_id)} if vector.conversion_multiplier_id else None,
        alternative_explanations={"countervailing_checks": [c.model_dump(mode="json") for c in countervailing_checks]},
        recommended_action=recommended_action_for_urgency(urgency.status, affected),
    )


def build_rotation_consequence_map(
    event: SourceEventRead,
    driver: DriverRead,
    corn_vector,
    soy_vector,
    corn_urgency: UrgencyAssessment,
    soy_urgency: UrgencyAssessment,
) -> ConsequenceMapCreate:
    """The crop_id=NULL rollup — purely comparative between the two vectors
    THIS event produced, not a re-run of the rotation engine (see module
    docstring)."""

    def _signed_weight(vector, urgency: UrgencyAssessment) -> tuple[int, str]:
        # A simple, explicit ranking for comparison purposes only — never
        # persisted as a dollar figure, never fed back into the engine.
        sign = -1 if vector.direction is Direction.DOWN else (1 if vector.direction is Direction.UP else 0)
        return sign * _URGENCY_RANK[urgency.status], vector.direction.value

    corn_weight, corn_dir = _signed_weight(corn_vector, corn_urgency)
    soy_weight, soy_dir = _signed_weight(soy_vector, soy_urgency)

    if corn_weight == soy_weight:
        rotation_direction = "neutral"
        consequence_type = ConsequenceType.MONITORING_REQUIREMENT
    elif corn_weight < soy_weight:
        rotation_direction = "toward_soy"  # corn pressured more (or soy favored more)
        consequence_type = ConsequenceType.ROTATION_ACREAGE_INCENTIVE
    else:
        rotation_direction = "toward_corn"
        consequence_type = ConsequenceType.ROTATION_ACREAGE_INCENTIVE

    overall_urgency = max((corn_urgency.status, soy_urgency.status), key=lambda u: _URGENCY_RANK[u])

    structured_output = {
        "event": {"id": str(event.id), "headline": event.headline, "event_date": event.event_date.isoformat()},
        "driver": {"name": driver.name, "category": driver.category.value},
        "rotation_effect": rotation_direction,
        "corn": {"direction": corn_dir, "urgency": corn_urgency.status.value},
        "soy": {"direction": soy_dir, "urgency": soy_urgency.status.value},
    }

    return ConsequenceMapCreate(
        event_id=event.id,
        crop_id=None,
        consequence_type=consequence_type,
        direction=rotation_direction,
        severity=overall_urgency.value,
        time_horizon=None,  # rollup has no single driver lag to bucket from
        confidence=ConfidenceLevel.NORMALIZED_ESTIMATE,
        structured_output=structured_output,
        evidence=None,
        assumptions=None,
        alternative_explanations=None,
        recommended_action=recommended_action_for_urgency(overall_urgency, rotation_direction != "neutral"),
    )
