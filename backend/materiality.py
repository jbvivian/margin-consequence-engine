"""Deterministic materiality gates and urgency scoring.

Guardrail 2.10: materiality, timing relevance, confirmation status, and
urgency are calculated HERE, in code, before any LLM ever sees the signal.
Guardrail §6: a signal is material because of measured thresholds — never
because a headline sounds dramatic. Nothing in this module reads narrative
text.

Everything tunable is data, not code:
- dollar/price gates come from driver_metadata.materiality_threshold,
- whether a driver is production-risk comes from driver_metadata.is_production_risk,
- a directional-only fallback urgency comes from driver_metadata.default_urgency,
- the critical growth-stage months come from the crop_critical_stages table
  (passed in by the caller as `critical_months`).

There are no domain constants left in this file — the former hardcoded
CRITICAL_STAGE_MONTHS dict and the substring-matching over prose are gone.
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict

from backend.enums import Unit, UrgencyStatus
from backend.normalization import NormalizationResult
from backend.schemas import DriverMetadataRead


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
    """Does a normalized dollar impact cross the driver's seeded USD/acre gate?

    Compares the FULL-PRECISION impact (usd_per_acre_unrounded) to the
    threshold, so a rounding choice can never flip a gate at a half-cent
    boundary. Never fires for directional-only results (Guardrail 2.9).
    """
    if not normalization.is_normalized or normalization.usd_per_acre_unrounded is None:
        return False, "no normalized dollar impact — threshold gate cannot fire"
    if metadata is None or metadata.materiality_threshold is None:
        return False, "driver has no seeded materiality threshold"
    if metadata.materiality_threshold_unit is not Unit.USD_PER_ACRE:
        return False, (
            f"driver threshold is in {metadata.materiality_threshold_unit}, "
            "not USD_PER_ACRE — handled by the price gate, not the dollar gate"
        )
    impact = abs(normalization.usd_per_acre_unrounded)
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
    """Same idea for USD_PER_BUSHEL-gated drivers (basis, ethanol, river,
    trade, output price). `price_move` is a confirmed, measured move in the
    driver's native price unit — not a narrative estimate.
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


def timing_gate(
    event_date: date, crop_code: str, critical_months: frozenset[int]
) -> tuple[bool, str]:
    """Is the event inside one of the crop's critical growth-stage months?

    `critical_months` is fetched from the crop_critical_stages table by the
    caller — no calendar is hardcoded here.
    """
    if event_date.month in critical_months:
        return True, (
            f"event month {event_date.month} is a critical growth stage for {crop_code} "
            "(from crop_critical_stages)"
        )
    return False, (
        f"event month {event_date.month} outside {crop_code} critical stages "
        f"{sorted(critical_months)}"
    )


def assess_urgency(
    normalization: NormalizationResult,
    metadata: Optional[DriverMetadataRead],
    event_date: date,
    crop_code: str,
    critical_months: frozenset[int] = frozenset(),
    confirmed_price_move: Optional[Decimal] = None,
    confirmed_price_move_unit: Optional[Unit] = None,
) -> UrgencyAssessment:
    """Deterministic urgency for one crop-specific impact.

    Rules (first match wins), mirroring TEST_SCENARIOS.md:
      1. Zero normalized impact ($0/acre exposure)                          -> Low
      2. Normalized dollar impact over the driver's seeded USD/acre gate     -> High
      3. Confirmed price move over the driver's seeded price-unit gate       -> High
      4. Production-risk driver (driver_metadata.is_production_risk) with the
         event inside the crop's critical-stage months                      -> High
      5. Normalized but under the dollar gate                                -> Medium
      6. Directional-only, but the driver carries a seeded default_urgency    -> that level
      7. Otherwise                                                           -> Low
    """
    reasons: list[str] = []

    if (
        normalization.is_normalized
        and normalization.usd_per_acre is not None
        and normalization.usd_per_acre == 0
    ):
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

    if metadata is not None and metadata.is_production_risk:
        fired, why = timing_gate(event_date, crop_code, critical_months)
        reasons.append(why)
        if fired:
            return UrgencyAssessment(status=UrgencyStatus.HIGH, reasons=tuple(reasons))

    if normalization.is_normalized and normalization.usd_per_acre is not None:
        reasons.append("normalized impact under the seeded gate — Medium, not High")
        return UrgencyAssessment(status=UrgencyStatus.MEDIUM, reasons=tuple(reasons))

    if metadata is not None and metadata.default_urgency is not None:
        reasons.append(
            f"driver seeded default_urgency = {metadata.default_urgency} (driver_metadata)"
        )
        return UrgencyAssessment(
            status=UrgencyStatus(metadata.default_urgency), reasons=tuple(reasons)
        )

    reasons.append("no gate fired")
    return UrgencyAssessment(status=UrgencyStatus.LOW, reasons=tuple(reasons))
