"""P4-10: the pure calculation core (no DB).

Covers every locked Ledger Math definition, the pivot interdependence rule,
posture with neutral bands, mixed states (Guardrail 2.12), the risk-adjusted
composite, and the subordinate ratio + divergence flag.
"""

from decimal import Decimal

import pytest

from backend.engine import (
    OPERATING_CAPITAL_BASE_CATEGORIES,
    CropEconomics,
    compute_crop_economics,
    compute_rotation,
)
from backend.enums import LedgerLineCategory, RotationPosture
from backend.tests.conftest import make_ledger_line


def make_econ(code, ret, roi, buffer, yield_="200", price="4.00"):
    """Construct a CropEconomics directly with controlled return/ROI/buffer, so
    the risk-adjusted majority vote can be tested on precise signal combos."""
    return CropEconomics(
        crop_code=code,
        expected_yield=Decimal(yield_),
        smoothed_price=Decimal(price),
        expected_revenue_per_acre=Decimal("0"),
        operating_cost_per_acre=Decimal("0"),
        operating_capital_base=Decimal("1"),
        total_cost_per_acre=Decimal("0"),
        impact_adjustment=Decimal("0"),
        expected_return_per_acre=Decimal(ret),
        margin_buffer=Decimal(buffer),
        return_on_operating_capital=Decimal(roi),
        pivot_distance=None,
    )

# Golden central-IL 2026 ledgers (mirrors the seeded farmdoc data exactly).
CORN_LINES = [
    make_ledger_line("corn_revenue", "1024.00", line_type="revenue", cost_class=None),
    make_ledger_line("government_payments", "56.00", line_type="revenue", cost_class=None,
                     include_in_metrics=False),
    make_ledger_line("nitrogen", "140.00"),
    make_ledger_line("phosphorus", "55.00"),
    make_ledger_line("potash", "34.00"),
    make_ledger_line("chemicals", "112.00"),
    make_ledger_line("seed", "123.00"),
    make_ledger_line("drying", "20.00"),
    make_ledger_line("storage", "9.00"),
    make_ledger_line("crop_insurance", "28.00"),
    make_ledger_line("machinery_repairs", "42.00"),
    make_ledger_line("diesel_fuel", "24.00"),
    make_ledger_line("hired_labor", "28.00"),
    make_ledger_line("interest_operating", "37.00"),
    make_ledger_line("machine_hire_lease", "22.00", cost_class="overhead"),
    make_ledger_line("utilities", "6.00", cost_class="overhead"),
    make_ledger_line("light_vehicle", "2.00", cost_class="overhead"),
    make_ledger_line("building_repair_rent", "6.00", cost_class="overhead"),
    make_ledger_line("farm_insurance", "14.00", cost_class="overhead"),
    make_ledger_line("misc_overhead", "10.00", cost_class="overhead"),
    make_ledger_line("machinery_depreciation", "80.00", cost_class="ownership"),
    make_ledger_line("building_depreciation", "16.00", cost_class="ownership"),
    make_ledger_line("land_rent", "327.00", cost_class="land"),
]
SOY_LINES = [
    make_ledger_line("soybean_revenue", "790.00", line_type="revenue", cost_class=None),
    make_ledger_line("government_payments", "56.00", line_type="revenue", cost_class=None,
                     include_in_metrics=False),
    make_ledger_line("nitrogen", "0.00"),
    make_ledger_line("phosphorus", "40.00"),
    make_ledger_line("potash", "26.00"),
    make_ledger_line("chemicals", "69.00"),
    make_ledger_line("seed", "79.00"),
    make_ledger_line("drying", "0.00"),
    make_ledger_line("storage", "4.00"),
    make_ledger_line("crop_insurance", "11.00"),
    make_ledger_line("machinery_repairs", "35.00"),
    make_ledger_line("diesel_fuel", "20.00"),
    make_ledger_line("hired_labor", "25.00"),
    make_ledger_line("interest_operating", "33.00"),
    make_ledger_line("machine_hire_lease", "19.00", cost_class="overhead"),
    make_ledger_line("utilities", "5.00", cost_class="overhead"),
    make_ledger_line("light_vehicle", "2.00", cost_class="overhead"),
    make_ledger_line("building_repair_rent", "10.00", cost_class="overhead"),
    make_ledger_line("farm_insurance", "15.00", cost_class="overhead"),
    make_ledger_line("misc_overhead", "12.00", cost_class="overhead"),
    make_ledger_line("machinery_depreciation", "74.00", cost_class="ownership"),
    make_ledger_line("building_depreciation", "15.00", cost_class="ownership"),
    make_ledger_line("land_rent", "327.00", cost_class="land"),
]

BANDS = dict(
    ratio_pivot_reference=Decimal("2.5"),
    neutral_band_return=Decimal("10.0"),
    neutral_band_roi=Decimal("0.01"),
)


def corn_econ(adjustment="0"):
    return compute_crop_economics(
        "CORN", Decimal("241"), Decimal("4.25"), CORN_LINES, Decimal(adjustment)
    )


def soy_econ(adjustment="0"):
    return compute_crop_economics(
        "SOY", Decimal("76"), Decimal("10.40"), SOY_LINES, Decimal(adjustment)
    )


# --- per-crop metrics (P3-04, P3-05, P3-07, P3-15) --------------------------

def test_corn_golden_numbers():
    e = corn_econ()
    assert e.expected_revenue_per_acre == Decimal("1024.25")   # 241 x 4.25 exactly
    assert e.operating_cost_per_acre == Decimal("652.00")
    assert e.operating_capital_base == Decimal("615.00")       # operating minus interest
    assert e.total_cost_per_acre == Decimal("1135.00")
    assert e.expected_return_per_acre == Decimal("-110.75")
    assert e.margin_buffer == Decimal("372.25")
    assert e.return_on_operating_capital == Decimal("-0.1801")


def test_soy_golden_numbers():
    e = soy_econ()
    assert e.expected_revenue_per_acre == Decimal("790.40")
    assert e.operating_cost_per_acre == Decimal("342.00")
    assert e.operating_capital_base == Decimal("309.00")
    assert e.total_cost_per_acre == Decimal("821.00")
    assert e.expected_return_per_acre == Decimal("-30.60")
    assert e.margin_buffer == Decimal("448.40")
    assert e.return_on_operating_capital == Decimal("-0.0990")


def test_revenue_is_yield_times_price_not_ledger_lines():
    # Ledger revenue lines (incl. the flagged ARC/PLC $56) must not leak into
    # the metric: 241 x 4.25 = 1024.25, not 1024.00 and not 1080.
    assert corn_econ().expected_revenue_per_acre == Decimal("1024.25")


def test_capital_base_excludes_interest_and_non_working_capital():
    assert LedgerLineCategory.INTEREST_OPERATING not in OPERATING_CAPITAL_BASE_CATEGORIES
    assert LedgerLineCategory.LAND_RENT not in OPERATING_CAPITAL_BASE_CATEGORIES
    assert LedgerLineCategory.MACHINERY_DEPRECIATION not in OPERATING_CAPITAL_BASE_CATEGORIES


def test_impact_adjustment_moves_return_not_buffer():
    shocked = corn_econ("-21.95")
    baseline = corn_econ()
    assert shocked.expected_return_per_acre == Decimal("-132.70")
    assert shocked.margin_buffer == baseline.margin_buffer  # buffer is cost-structure, not shock
    assert shocked.return_on_operating_capital == Decimal("-0.2158")  # -132.70/615


def test_zero_capital_base_refuses():
    lines = [make_ledger_line("land_rent", "327.00", cost_class="land")]
    with pytest.raises(ValueError, match="capital base"):
        compute_crop_economics("CORN", Decimal("241"), Decimal("4.25"), lines)


# --- rotation level (P3-06, P3-08, P3-09, P3-10, P3-16) ---------------------

def test_pivot_is_none_until_rotation():
    assert corn_econ().pivot_distance is None
    assert soy_econ().pivot_distance is None


def test_rotation_golden_numbers():
    rot = compute_rotation(corn_econ(), soy_econ(), **BANDS)
    assert rot.raw_return_spread == Decimal("-80.15")
    assert rot.roi_spread == Decimal("-0.0811")
    assert rot.margin_buffer_spread == Decimal("-76.15")
    assert rot.corn.pivot_distance == Decimal("0.33")    # must RISE to cross over
    assert rot.soy.pivot_distance == Decimal("-1.05")    # must FALL to cross over
    assert rot.rotation_posture is RotationPosture.SOY_FAVORED
    assert rot.risk_adjusted_rotation_posture == "soy_favored (3-0: soy on margin, capital efficiency, buffer)"
    assert rot.soy_corn_price_ratio == Decimal("2.447")
    assert rot.ratio_signal is RotationPosture.CORN_FAVORED
    assert rot.ratio_divergence_flag is True             # cost side moves the rotation
    assert rot.posture_reasons                            # audit trail always present


def test_pivot_signs_flip_with_spread():
    # Make corn the winner: corn return -110.75+100 = -10.75 => spread
    # -10.75 - (-30.60) = +19.85
    rot = compute_rotation(corn_econ("100"), soy_econ(), **BANDS)
    assert rot.raw_return_spread == Decimal("19.85")
    assert rot.corn.pivot_distance == Decimal("-0.08")   # corn must now FALL
    assert rot.soy.pivot_distance == Decimal("0.26")     # soy must now RISE


def test_neutral_band_yields_neutral():
    # Both signals must sit inside their bands. corn +130.75 => return 20.00;
    # soy +40.70 => return 10.10. Spread 9.90 (inside ±10); ROI 20/615=0.0325
    # vs 10.10/309=0.0327 => spread -0.0002 (inside ±0.01).
    rot = compute_rotation(corn_econ("130.75"), soy_econ("40.70"), **BANDS)
    assert rot.raw_return_spread == Decimal("9.90")
    assert abs(rot.roi_spread) <= Decimal("0.01")
    assert rot.rotation_posture is RotationPosture.NEUTRAL


def test_roi_breaks_the_tie_when_return_is_neutral():
    # Return spread inside the band but ROI decisive => posture follows
    # capital efficiency (the corn +75 case: spread -5.15, ROI +0.0409 corn).
    rot = compute_rotation(corn_econ("75"), soy_econ(), **BANDS)
    assert rot.raw_return_spread == Decimal("-5.15")
    assert rot.roi_spread == Decimal("0.0409")
    assert rot.rotation_posture is RotationPosture.CORN_FAVORED
    assert any("follows capital efficiency" in r for r in rot.posture_reasons)


def test_mixed_posture_is_a_valid_state():
    # Guardrail 2.12: corn may win on raw return while soy wins on capital
    # efficiency. Construct it directly — corn with a large capital base wins
    # $/acre; soy's small base wins ROI.
    lines = [
        make_ledger_line("seed", "600.00"),               # corn: huge capital base
        make_ledger_line("land_rent", "100.00", cost_class="land"),
    ]
    corn_custom = compute_crop_economics("CORN", Decimal("241"), Decimal("4.25"), lines)
    # corn: revenue 1024.25, total 700 => return 324.25; base 600 => ROI 0.5404
    soy_custom = soy_econ("340")
    # soy: return -30.60+340 = 309.40 (trails corn's 324.25 on $/acre)
    #      ROI 309.40/309 = 1.0013 (beats corn's 0.5404 decisively)
    rot = compute_rotation(corn_custom, soy_custom, **BANDS)
    assert rot.raw_return_spread == Decimal("14.85")      # corn ahead on $/acre
    assert rot.roi_spread < Decimal("-0.01")              # soy ahead on ROI
    # HEADLINE posture (margin vs ROI) is MIXED — the point of this test.
    assert rot.rotation_posture is RotationPosture.MIXED
    # RISK-ADJUSTED adds buffer as a third vote; here soy also wins buffer, so
    # the majority resolves to soy 2-1 (margin is corn's lone vote).
    assert rot.risk_adjusted_rotation_posture.startswith("soy_favored (2-1")


def test_risk_adjusted_majority_vote_2_1_corn():
    # margin corn, ROI corn, buffer soy -> corn wins 2-1 (NOT mixed). This is
    # the H1 fix: the prior code collapsed any dissent to mixed.
    corn = make_econ("CORN", ret="100", roi="0.20", buffer="100")
    soy = make_econ("SOY", ret="50", roi="0.10", buffer="150")
    rot = compute_rotation(corn, soy, **BANDS)
    assert rot.risk_adjusted_rotation_posture.startswith("corn_favored (2-1")
    assert "soy on buffer" in rot.risk_adjusted_rotation_posture  # dissent still visible


def test_risk_adjusted_majority_vote_2_1_soy():
    corn = make_econ("CORN", ret="50", roi="0.10", buffer="150")
    soy = make_econ("SOY", ret="100", roi="0.20", buffer="100")
    rot = compute_rotation(corn, soy, **BANDS)
    assert rot.risk_adjusted_rotation_posture.startswith("soy_favored (2-1")
    assert "corn on buffer" in rot.risk_adjusted_rotation_posture


def test_risk_adjusted_mixed_only_on_genuine_tie():
    # margin corn, ROI soy, buffer neutral -> 1-1 tie -> mixed.
    corn = make_econ("CORN", ret="100", roi="0.10", buffer="100")
    soy = make_econ("SOY", ret="50", roi="0.20", buffer="105")  # buffer spread -5, inside band
    rot = compute_rotation(corn, soy, **BANDS)
    assert rot.risk_adjusted_rotation_posture.startswith("mixed (1-1")


def test_ratio_divergence_quiet_when_aligned():
    # Corn favored posture + ratio below reference (also corn) => no divergence.
    rot = compute_rotation(corn_econ("100"), soy_econ(), **BANDS)
    assert rot.rotation_posture is RotationPosture.CORN_FAVORED
    assert rot.ratio_signal is RotationPosture.CORN_FAVORED
    assert rot.ratio_divergence_flag is False


def test_ratio_is_subordinate_reference_only():
    # The ratio NEVER changes posture — identical economics, different
    # reference threshold => same posture, different flag state only.
    low_ref = compute_rotation(corn_econ(), soy_econ(),
                               ratio_pivot_reference=Decimal("2.0"),
                               neutral_band_return=Decimal("10.0"),
                               neutral_band_roi=Decimal("0.01"))
    high_ref = compute_rotation(corn_econ(), soy_econ(),
                                ratio_pivot_reference=Decimal("2.5"),
                                neutral_band_return=Decimal("10.0"),
                                neutral_band_roi=Decimal("0.01"))
    assert low_ref.rotation_posture == high_ref.rotation_posture
    assert low_ref.ratio_signal is RotationPosture.SOY_FAVORED    # 2.447 > 2.0
    assert low_ref.ratio_divergence_flag is False                  # aligned with soy posture
    assert high_ref.ratio_divergence_flag is True                  # opposed
