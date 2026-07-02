"""The deterministic margin engine — pure calculation, no I/O, no LLM.

Implements the locked Ledger Math definitions from ARCHITECTURE_GUARDRAILS.md.
Every function here is deterministic: same inputs, same outputs, always. All
money is Decimal. Nothing in this module reads the network, the database, or
an environment variable — inputs arrive as validated Pydantic models and the
caller (snapshot_writer.py, event_processor.py) owns all I/O.

Key structural rule (Ledger Math, "Pivot Distance"): pivot distance depends on
the OTHER crop's return, so no crop's economics are final until both crops
have been computed at the rotation level. That is why compute_crop_economics()
returns pivot_distance=None and only compute_rotation() fills it in.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict

from backend.enums import (
    CostClass,
    LedgerLineCategory,
    LineType,
    RotationPosture,
)
from backend.schemas import EnterpriseLedgerLineRead

CENTS = Decimal("0.01")
ROI_PRECISION = Decimal("0.0001")
RATIO_PRECISION = Decimal("0.001")

# Operating Capital Base (ARCHITECTURE_GUARDRAILS Ledger Math): the nine named
# working-capital-intensive categories. Deliberately category-driven, not
# cost_class-driven, because the definition names categories — and explicitly
# may exclude interest to avoid double-counting the cost of capital (we do).
OPERATING_CAPITAL_BASE_CATEGORIES = frozenset(
    {
        LedgerLineCategory.SEED,
        LedgerLineCategory.NITROGEN,
        LedgerLineCategory.PHOSPHORUS,
        LedgerLineCategory.POTASH,
        LedgerLineCategory.CHEMICALS,
        LedgerLineCategory.DIESEL_FUEL,
        LedgerLineCategory.MACHINERY_REPAIRS,
        LedgerLineCategory.HIRED_LABOR,
        LedgerLineCategory.DRYING,
        LedgerLineCategory.STORAGE,
        LedgerLineCategory.CROP_INSURANCE,
    }
)


class CropEconomics(BaseModel):
    """One crop's margin state. pivot_distance stays None until the rotation
    step fills it in — a crop snapshot is not final in isolation.
    """

    model_config = ConfigDict(extra="forbid")

    crop_code: str
    expected_yield: Decimal
    smoothed_price: Decimal
    expected_revenue_per_acre: Decimal
    operating_cost_per_acre: Decimal
    operating_capital_base: Decimal
    total_cost_per_acre: Decimal
    impact_adjustment: Decimal          # signed net of applied shock impacts, $/acre
    expected_return_per_acre: Decimal   # revenue - TOTAL cost + impact_adjustment
    margin_buffer: Decimal              # revenue - OPERATING cost
    return_on_operating_capital: Decimal
    pivot_distance: Optional[Decimal] = None


class RotationEconomics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corn: CropEconomics                 # with pivot_distance finalized
    soy: CropEconomics                  # with pivot_distance finalized
    raw_return_spread: Decimal          # corn return - soy return
    roi_spread: Decimal                 # corn ROI - soy ROI
    margin_buffer_spread: Decimal       # corn buffer - soy buffer (risk adjustment input)
    rotation_posture: RotationPosture
    risk_adjusted_rotation_posture: str
    soy_corn_price_ratio: Decimal
    ratio_signal: RotationPosture       # what the ratio alone would say
    ratio_divergence_flag: bool
    posture_reasons: tuple[str, ...]    # audit trail for how posture was derived


# ---------------------------------------------------------------------------
# Per-crop economics (P3-04, P3-05, P3-07, P3-15)
# ---------------------------------------------------------------------------

def compute_crop_economics(
    crop_code: str,
    expected_yield: Decimal,
    smoothed_price: Decimal,
    ledger_lines: list[EnterpriseLedgerLineRead],
    impact_adjustment: Decimal = Decimal("0"),
) -> CropEconomics:
    """Locked Ledger Math, per crop.

    - Expected Revenue = yield x smoothed price. Ledger revenue LINES are not
      summed into this metric — lines flagged include_in_metrics=false (ARC/PLC)
      exist for reconciliation only, and even flagged-true revenue lines are
      informational (the metric definition is yield x price, full stop).
    - Operating Cost = cost lines with cost_class='operating'.
    - Total Cost = all cost lines (operating + overhead + ownership + land).
    - Operating Capital Base = the nine named categories (excludes interest).
    - Expected Return = revenue - total cost + signed impact adjustment.
    - Margin Buffer = revenue - operating cost.
    - ROI = expected return / operating capital base.

    `impact_adjustment` is the signed net of accepted, normalized shock
    impacts ($/acre): margin pressure arrives negative. Callers pass 0 for a
    baseline (no-shock) snapshot.
    """
    cost_lines = [l for l in ledger_lines if l.line_type is LineType.COST]

    operating = sum(
        (l.amount_per_acre for l in cost_lines if l.cost_class is CostClass.OPERATING),
        Decimal("0"),
    )
    total = sum((l.amount_per_acre for l in cost_lines), Decimal("0"))
    capital_base = sum(
        (
            l.amount_per_acre
            for l in cost_lines
            if l.category in OPERATING_CAPITAL_BASE_CATEGORIES
        ),
        Decimal("0"),
    )

    revenue = (expected_yield * smoothed_price).quantize(CENTS, rounding=ROUND_HALF_UP)
    expected_return = (revenue - total + impact_adjustment).quantize(CENTS, rounding=ROUND_HALF_UP)
    margin_buffer = (revenue - operating).quantize(CENTS, rounding=ROUND_HALF_UP)

    if capital_base <= 0:
        raise ValueError(
            f"{crop_code}: operating capital base is {capital_base} — a ledger without "
            "working-capital categories cannot produce a capital-efficiency comparison"
        )
    roi = (expected_return / capital_base).quantize(ROI_PRECISION, rounding=ROUND_HALF_UP)

    return CropEconomics(
        crop_code=crop_code,
        expected_yield=expected_yield,
        smoothed_price=smoothed_price,
        expected_revenue_per_acre=revenue,
        operating_cost_per_acre=operating.quantize(CENTS, rounding=ROUND_HALF_UP),
        operating_capital_base=capital_base.quantize(CENTS, rounding=ROUND_HALF_UP),
        total_cost_per_acre=total.quantize(CENTS, rounding=ROUND_HALF_UP),
        impact_adjustment=impact_adjustment.quantize(CENTS, rounding=ROUND_HALF_UP),
        expected_return_per_acre=expected_return,
        margin_buffer=margin_buffer,
        return_on_operating_capital=roi,
        pivot_distance=None,  # finalized at rotation level only
    )


# ---------------------------------------------------------------------------
# Rotation-level economics (P3-06, P3-08, P3-09, P3-10, P3-16)
# ---------------------------------------------------------------------------

def _signal(spread: Decimal, neutral_band: Decimal) -> RotationPosture:
    """Which crop a signed corn-minus-soy spread favors, inside a neutral band."""
    if spread > neutral_band:
        return RotationPosture.CORN_FAVORED
    if spread < -neutral_band:
        return RotationPosture.SOY_FAVORED
    return RotationPosture.NEUTRAL


def compute_rotation(
    corn: CropEconomics,
    soy: CropEconomics,
    ratio_pivot_reference: Decimal,
    neutral_band_return: Decimal,
    neutral_band_roi: Decimal,
    neutral_band_buffer: Optional[Decimal] = None,
) -> RotationEconomics:
    """Rotation comparison + pivot finalization.

    All thresholds come from the rotation_thresholds table (fetched by the
    caller) — never hardcoded here. neutral_band_buffer defaults to the return
    band if the caller doesn't supply a dedicated one.
    """
    if neutral_band_buffer is None:
        neutral_band_buffer = neutral_band_return
    reasons: list[str] = []

    # Spreads (P3-08, P3-09)
    spread = (corn.expected_return_per_acre - soy.expected_return_per_acre).quantize(CENTS)
    roi_spread = (
        corn.return_on_operating_capital - soy.return_on_operating_capital
    ).quantize(ROI_PRECISION)
    buffer_spread = (corn.margin_buffer - soy.margin_buffer).quantize(CENTS)

    # Pivot distances (P3-06) — the reason neither crop was final until now.
    # Corn pivot = -(spread) / corn yield ; Soy pivot = (spread) / soy yield.
    # Signed: negative = that crop's price must FALL to reach crossover,
    # positive = must RISE (ARCHITECTURE_GUARDRAILS Ledger Math).
    corn_final = corn.model_copy(
        update={"pivot_distance": (-spread / corn.expected_yield).quantize(CENTS)}
    )
    soy_final = soy.model_copy(
        update={"pivot_distance": (spread / soy.expected_yield).quantize(CENTS)}
    )

    # Headline posture (P3-10): raw-return signal vs capital-efficiency signal.
    return_signal = _signal(spread, neutral_band_return)
    roi_signal = _signal(roi_spread, neutral_band_roi)
    reasons.append(f"return spread {spread} $/acre -> {return_signal.value} (band ±{neutral_band_return})")
    reasons.append(f"ROI spread {roi_spread} -> {roi_signal.value} (band ±{neutral_band_roi})")

    if return_signal is roi_signal:
        posture = return_signal
    elif return_signal is RotationPosture.NEUTRAL:
        posture = roi_signal
        reasons.append("return signal neutral — posture follows capital efficiency")
    elif roi_signal is RotationPosture.NEUTRAL:
        posture = return_signal
        reasons.append("ROI signal neutral — posture follows raw return")
    else:
        posture = RotationPosture.MIXED
        reasons.append(
            "raw return and capital efficiency favor different crops — mixed posture "
            "(a valid, expected state per Guardrail 2.12)"
        )

    # Risk-adjusted posture (P3-10): a true MAJORITY VOTE across three
    # deterministic signals — margin, capital efficiency, and the margin-buffer
    # cushion. Whichever crop wins more signals wins (2-of-3 is a win); "mixed"
    # is reserved for a genuine tie (1-1 with one neutral). This is the
    # corrected behavior — the prior implementation collapsed any single
    # dissenting signal to "mixed", which is not a majority vote.
    buffer_signal = _signal(buffer_spread, neutral_band_buffer)
    signals = {
        "margin": return_signal,
        "capital efficiency": roi_signal,
        "buffer": buffer_signal,
    }
    corn_votes = [k for k, s in signals.items() if s is RotationPosture.CORN_FAVORED]
    soy_votes = [k for k, s in signals.items() if s is RotationPosture.SOY_FAVORED]
    cn, sn = len(corn_votes), len(soy_votes)

    if cn == 0 and sn == 0:
        risk_adjusted = "neutral (margin, capital efficiency, and buffer all inside neutral bands)"
    elif cn > sn:
        dissent = f", soy on {', '.join(soy_votes)}" if soy_votes else ""
        risk_adjusted = f"corn_favored ({cn}-{sn}: corn on {', '.join(corn_votes)}{dissent})"
    elif sn > cn:
        dissent = f", corn on {', '.join(corn_votes)}" if corn_votes else ""
        risk_adjusted = f"soy_favored ({sn}-{cn}: soy on {', '.join(soy_votes)}{dissent})"
    else:
        # Genuine split (1-1, one signal neutral) — not out-votable.
        risk_adjusted = (
            f"mixed ({cn}-{sn}: corn on {', '.join(corn_votes)}; soy on {', '.join(soy_votes)})"
        )
    reasons.append(f"buffer spread {buffer_spread} $/acre -> {buffer_signal.value}")
    reasons.append(f"risk-adjusted: {risk_adjusted}")

    # Soy:corn price ratio (P3-16) — SUBORDINATE reference, never co-equal
    # with the return/ROI posture (ARCHITECTURE_GUARDRAILS Ledger Math).
    ratio = (soy.smoothed_price / corn.smoothed_price).quantize(RATIO_PRECISION)
    if ratio > ratio_pivot_reference:
        ratio_signal = RotationPosture.SOY_FAVORED   # soy price rich vs corn
    elif ratio < ratio_pivot_reference:
        ratio_signal = RotationPosture.CORN_FAVORED  # soy price cheap vs corn
    else:
        ratio_signal = RotationPosture.NEUTRAL

    # Divergence flag: diagnostic, not decisional. Fires only on strict
    # opposition — the ratio names one crop while the cost-aware posture names
    # the other. Divergence means a COST-side driver (not price) is moving the
    # rotation.
    opposed = {
        (RotationPosture.CORN_FAVORED, RotationPosture.SOY_FAVORED),
        (RotationPosture.SOY_FAVORED, RotationPosture.CORN_FAVORED),
    }
    divergence = (ratio_signal, posture) in opposed
    reasons.append(
        f"soy:corn ratio {ratio} vs reference {ratio_pivot_reference} -> "
        f"{ratio_signal.value}; divergence flag {'FIRES' if divergence else 'quiet'}"
    )

    return RotationEconomics(
        corn=corn_final,
        soy=soy_final,
        raw_return_spread=spread,
        roi_spread=roi_spread,
        margin_buffer_spread=buffer_spread,
        rotation_posture=posture,
        risk_adjusted_rotation_posture=risk_adjusted,
        soy_corn_price_ratio=ratio,
        ratio_signal=ratio_signal,
        ratio_divergence_flag=divergence,
        posture_reasons=tuple(reasons),
    )
