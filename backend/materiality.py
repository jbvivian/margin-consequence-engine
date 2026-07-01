"""Deterministic materiality gates and urgency scoring.

Guardrail 2.10: materiality, timing relevance, confirmation status, and
urgency are calculated HERE, in code, before any LLM ever sees the signal.
Guardrail §6: a signal is material because of measured thresholds — never
because a headline sounds dramatic. Nothing in this module reads narrative
text.

Thresholds are NEVER hardcoded: every dollar/price gate comes from
driver_metadata.materiality_threshold (seeded from TEST_SCENARIOS.md), and
posture bands come from rotation_thresholds. The only constants in this file
are agronomic calendar facts (critical growth stage months), which are timing
metadata, not tunable thresholds — kept here with their source until
driver_metadata grows a structured timing column.
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict

from backend.enums import Unit, UrgencyStatus
from backend.normalization import NormalizationResult
from backend.schemas import DriverMetadataRead

# Agronomic critical-stage calendar (source: driver_metadata.decision_window
# text for weather_yield: "corn pollination (~July), soy pod fill (~Aug)").
# Timing facts, not thresholds. Structured here so the timing gate is
# deterministic and testable; TODO(Phase 4+): move into a structured
# driver_metadata column so it lives with the rest of the driver metadata.
CRITICAL_STAGE_MONTHS: dict[str, frozenset[int]] = {
    "CORN": frozenset({7}),      # pollination
    "SOY": frozenset({8}),       # pod fill
}


class UrgencyAssessment(BaseModel):
    """A deterministic urgency verdict plus the reasons that produced it.

    The reasons list is part of the audit trail — the LLM layer (Phase 8)
    may restate them but can never change the status (Guardrail 2.11).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: UrgencyStatus
    reasons: tuple[str, ...]


def threshold_gate(
    normalization: NormalizationResult,
    metadata: Optional[DriverMetadataRead],
) -> tuple[bool, str]:
    """Does a normalized dollar impact cross the driver's seeded threshold?

    Returns (fired, reason). Never fires for directional-only results — a
    signal without a defensible dollar figure cannot cross a dollar gate
    (Guardrail 2.9).
    """
    if not normalization.is_normalized or normalization.usd_per_acre is None:
        return False, "no normalized dollar impact — threshold gate cannot fire"
    if metadata is None or metadata.materiality_threshold is None:
        return False, "driver has no seeded materiality threshold"
    if metadata.materiality_threshold_unit is not Unit.USD_PER_ACRE:
        return False, (
            f"driver threshold is in {metadata.materiality_threshold_unit}, "
            "not USD_PER_ACRE — not comparable to a per-acre impact"
        )
    impact = abs(normalization.usd_per_acre)
    if impact > metadata.materiality_threshold:
        return True, (
            f"|impact| {impact} USD/acre > threshold {metadata.materiality_threshold} "
            "USD/acre (seeded in driver_metadata)"
        )
    return False, (
        f"|impact| {impact} USD/acre <= threshold {metadata.materiality_threshold} USD/acre"
    )


def price_threshold_gate(
    price_move: Optional[Decimal],
    price_move_unit: Optional[Unit],
    metadata: Optional[DriverMetadataRead],
) -> tuple[bool, str]:
    """Same idea for USD_PER_BUSHEL-gated drivers (basis, ethanol, river).

    `price_move` is a confirmed, measured move in the driver's native price
    unit (e.g., a basis move in $/bu) — not a narrative estimate.
    """
    if price_move is None or price_move_unit is None:
        return False, "no confirmed price move supplied"
    if metadata is None or metadata.materiality_threshold is None:
        return False, "driver has no seeded materiality threshold"
    if metadata.materiality_threshold_unit != price_move_unit:
        return False, (
            f"threshold unit {metadata.materiality_threshold_unit} does not match "
            f"move unit {price_move_unit}"
        )
    if abs(price_move) > metadata.materiality_threshold:
        return True, (
            f"|move| {abs(price_move)} {price_move_unit.value} > threshold "
            f"{metadata.materiality_threshold} (seeded in driver_metadata)"
        )
    return False, (
        f"|move| {abs(price_move)} {price_move_unit.value} <= threshold "
        f"{metadata.materiality_threshold}"
    )


def timing_gate(event_date: date, crop_code: str) -> tuple[bool, str]:
    """Is the event inside the crop's critical growth-stage window?"""
    months = CRITICAL_STAGE_MONTHS.get(crop_code, frozenset())
    if event_date.month in months:
        return True, (
            f"event month {event_date.month} is a critical growth stage for {crop_code} "
            "(corn pollination ~Jul / soy pod fill ~Aug)"
        )
    return False, f"event month {event_date.month} outside critical stages for {crop_code}"


def assess_urgency(
    normalization: NormalizationResult,
    metadata: Optional[DriverMetadataRead],
    event_date: date,
    crop_code: str,
    confirmed_price_move: Optional[Decimal] = None,
    confirmed_price_move_unit: Optional[Unit] = None,
) -> UrgencyAssessment:
    """Deterministic urgency for one crop-specific impact.

    Rules (in order — first match wins), mirroring TEST_SCENARIOS.md:
      1. Normalized dollar impact over the driver's seeded USD/acre gate  -> High
      2. Confirmed price move over the driver's seeded price-unit gate    -> High
      3. Production-risk driver inside the crop's critical stage window   -> High
      4. Directional-only or under-threshold, but material driver context
         (a seeded default_materiality mentioning a Medium/lagged posture,
         or a normalized-but-under-gate impact)                           -> Medium
      5. Otherwise                                                        -> Low

    A zero-dollar normalized impact (e.g., soy on a nitrogen shock — $0 by
    agronomy) is explicitly not urgent: the honest output is Low.
    """
    reasons: list[str] = []

    # Zero impact: nothing to escalate.
    if normalization.is_normalized and normalization.usd_per_acre is not None:
        if normalization.usd_per_acre == 0:
            return UrgencyAssessment(
                status=UrgencyStatus.LOW,
                reasons=("normalized impact is exactly $0/acre — no exposure for this crop",),
            )

    fired, why = threshold_gate(normalization, metadata)
    reasons.append(why)
    if fired:
        return UrgencyAssessment(status=UrgencyStatus.HIGH, reasons=tuple(reasons))

    fired, why = price_threshold_gate(confirmed_price_move, confirmed_price_move_unit, metadata)
    reasons.append(why)
    if fired:
        return UrgencyAssessment(status=UrgencyStatus.HIGH, reasons=tuple(reasons))

    is_production_risk = bool(
        metadata is not None
        and metadata.default_materiality is not None
        and "critical growth stage" in metadata.default_materiality.lower()
    )
    if is_production_risk:
        fired, why = timing_gate(event_date, crop_code)
        reasons.append(why)
        if fired:
            return UrgencyAssessment(status=UrgencyStatus.HIGH, reasons=tuple(reasons))

    # Medium: normalized-but-under-gate, or a driver whose seeded default
    # explicitly carries a Medium/lagged posture (e.g., interest rates).
    if normalization.is_normalized and normalization.usd_per_acre is not None:
        reasons.append("normalized impact under the seeded gate — Medium, not High")
        return UrgencyAssessment(status=UrgencyStatus.MEDIUM, reasons=tuple(reasons))
    if (
        metadata is not None
        and metadata.default_materiality is not None
        and "medium" in metadata.default_materiality.lower()
    ):
        reasons.append(
            f"driver default materiality: {metadata.default_materiality!r} (seeded)"
        )
        return UrgencyAssessment(status=UrgencyStatus.MEDIUM, reasons=tuple(reasons))

    reasons.append("no gate fired")
    return UrgencyAssessment(status=UrgencyStatus.LOW, reasons=tuple(reasons))
