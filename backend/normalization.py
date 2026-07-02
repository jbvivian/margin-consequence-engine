"""Normalization: raw signal in its native unit -> USD per acre.

Implements the Rule of the Conversion Table (ARCHITECTURE_GUARDRAILS.md §2.8):

    All conversions must pass through explicit records in the single
    `conversion_multipliers` table. If a valid conversion record is missing,
    stale, low-confidence, or inapplicable, the system defaults to
    Directional Pressure Only. The conversion path is preserved in the
    audit trail.

There is deliberately NO unit math in this module beyond `magnitude x
multiplier` — application rates, nutrient contents, and per-acre usage all
live in the database record, never in Python (enforcement row 8 in the
guardrails). If a conversion someday needs more than a linear multiplier, it
uses method='formula' and must be implemented as an explicit, named formula —
not inline arithmetic.

No LLM involvement (Guardrail 2.10).
"""

from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from backend.enums import ConfidenceLevel, ConversionMethod, Unit
from backend.schemas import ConversionMultiplierRead

# Confidence levels a conversion record must have for its output to be a
# defensible dollar figure. 'Low confidence' or absent => directional only
# (Guardrail 2.9 — no fake precision).
ACCEPTABLE_CONVERSION_CONFIDENCE = frozenset(
    {
        ConfidenceLevel.HIGH,
        ConfidenceLevel.MEDIUM,
        ConfidenceLevel.CONFIRMED,
        ConfidenceLevel.NORMALIZED_ESTIMATE,
    }
)


class NormalizationStatus(str, Enum):
    NORMALIZED = "normalized"
    DIRECTIONAL_ONLY = "directional_only"


class NormalizationResult(BaseModel):
    """Outcome of one normalization attempt, with its audit trail.

    usd_per_acre is present iff status == NORMALIZED — mirroring the DB CHECK
    on crop_driver_impact_vectors (a dollar figure requires a conversion
    record).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: NormalizationStatus
    usd_per_acre: Optional[Decimal] = None            # rounded to cents — for storage/display
    usd_per_acre_unrounded: Optional[Decimal] = None  # full precision — for threshold comparison
    conversion_multiplier_id: Optional[UUID] = None
    reason: str  # why normalized / why directional-only — audit trail text
    confidence: ConfidenceLevel

    @property
    def is_normalized(self) -> bool:
        return self.status is NormalizationStatus.NORMALIZED


def directional_only(reason: str) -> NormalizationResult:
    return NormalizationResult(
        status=NormalizationStatus.DIRECTIONAL_ONLY,
        usd_per_acre=None,
        conversion_multiplier_id=None,
        reason=reason,
        confidence=ConfidenceLevel.DIRECTIONAL_ONLY,
    )


def normalize_impact(
    magnitude: Decimal,
    magnitude_unit: Unit,
    conversion: Optional[ConversionMultiplierRead],
    crop_year_id: Optional[UUID] = None,
) -> NormalizationResult:
    """Convert a signal magnitude in its native unit into USD/acre.

    `conversion` is the record fetched for (driver, crop, region, crop year) —
    or None when no record exists. Every gate that fails falls back to
    Directional Pressure Only with the failure spelled out in `reason`
    (Guardrail 2.8: missing, stale, low-confidence, or inapplicable).
    """
    if conversion is None:
        return directional_only("no conversion record for this driver/crop/region/crop-year")

    if conversion.unit_from != magnitude_unit:
        return directional_only(
            f"conversion record inapplicable: expects {conversion.unit_from.value}, "
            f"signal is {magnitude_unit.value}"
        )

    if conversion.unit_to != Unit.USD_PER_ACRE:
        return directional_only(
            f"conversion record does not target USD_PER_ACRE (targets {conversion.unit_to.value})"
        )

    if conversion.confidence not in ACCEPTABLE_CONVERSION_CONFIDENCE:
        return directional_only(
            f"conversion record confidence {conversion.confidence.value!r} below the bar "
            "for a defensible dollar figure"
        )

    # Staleness: a conversion is pinned to a crop year. If the caller states
    # the crop year in play and the record disagrees, the record is stale.
    if (
        crop_year_id is not None
        and conversion.crop_year_id is not None
        and conversion.crop_year_id != crop_year_id
    ):
        return directional_only("conversion record is for a different crop year (stale)")

    if conversion.method is ConversionMethod.LINEAR and conversion.multiplier is not None:
        raw = magnitude * conversion.multiplier
        usd = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return NormalizationResult(
            status=NormalizationStatus.NORMALIZED,
            usd_per_acre=usd,
            usd_per_acre_unrounded=raw,
            conversion_multiplier_id=conversion.id,
            reason=(
                f"{magnitude} {magnitude_unit.value} x multiplier {conversion.multiplier} "
                f"= {usd} USD_PER_ACRE [conversion {conversion.id}, source: {conversion.source}]"
            ),
            confidence=conversion.confidence,
        )

    # method='formula' records exist in the schema for non-linear cases, but no
    # formula evaluator ships until a real one is needed — evaluating free-text
    # formulas would be exactly the kind of hidden unit math the guardrails ban.
    return directional_only(
        f"conversion record method {conversion.method!r} has no implemented evaluator "
        "(only 'linear' is supported in v1)"
    )
