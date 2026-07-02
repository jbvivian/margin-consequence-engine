"""P4-08: the Rule of the Conversion Table, unit-tested (no DB).

Every gate that can force Directional Pressure Only gets a test — missing,
unit-mismatched, wrong-target, low-confidence, stale, and unimplemented-method
records (Guardrails 2.8, 2.9).
"""

from decimal import Decimal
from uuid import uuid4

from backend.enums import ConfidenceLevel, Unit
from backend.normalization import NormalizationStatus, normalize_impact
from backend.tests.conftest import make_conversion


def test_linear_conversion_normalizes():
    conv = make_conversion(multiplier="0.109756")
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv)
    assert res.is_normalized
    assert res.usd_per_acre == Decimal("21.95")  # quantized to cents
    assert res.conversion_multiplier_id == conv.id
    assert "multiplier" in res.reason and "source" in res.reason  # audit trail


def test_missing_record_is_directional_only():
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, None)
    assert res.status is NormalizationStatus.DIRECTIONAL_ONLY
    assert res.usd_per_acre is None
    assert res.confidence is ConfidenceLevel.DIRECTIONAL_ONLY
    assert "no conversion record" in res.reason


def test_unit_mismatch_is_directional_only():
    conv = make_conversion(unit_from="USD_PER_GALLON")
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv)
    assert not res.is_normalized
    assert "inapplicable" in res.reason


def test_wrong_target_unit_is_directional_only():
    conv = make_conversion(unit_to="USD_PER_BUSHEL")
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv)
    assert not res.is_normalized
    assert "USD_PER_ACRE" in res.reason


def test_low_confidence_record_is_directional_only():
    conv = make_conversion(confidence="Low confidence")
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv)
    assert not res.is_normalized
    assert "confidence" in res.reason


def test_stale_crop_year_is_directional_only():
    record_year, current_year = uuid4(), uuid4()
    conv = make_conversion(crop_year_id=record_year)
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv, crop_year_id=current_year)
    assert not res.is_normalized
    assert "stale" in res.reason


def test_matching_crop_year_normalizes():
    year = uuid4()
    conv = make_conversion(crop_year_id=year)
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv, crop_year_id=year)
    assert res.is_normalized


def test_formula_method_has_no_evaluator_yet():
    # Free-text formula evaluation would be hidden unit math — v1 refuses.
    conv = make_conversion(multiplier=None, method="formula", formula="x * 2")
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, conv)
    assert not res.is_normalized
    assert "no implemented evaluator" in res.reason


def test_result_is_frozen():
    res = normalize_impact(Decimal("200"), Unit.USD_PER_TON, make_conversion())
    try:
        res.usd_per_acre = Decimal("999")
        assert False, "NormalizationResult must be immutable"
    except Exception:
        pass
