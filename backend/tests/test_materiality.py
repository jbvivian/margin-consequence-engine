"""P4-09: deterministic gates and urgency, unit-tested (no DB).

Rule 5 of TEST_SCENARIOS "what passing means": the urgency gate fires only
when the stated threshold is crossed — never because of narrative content.
There is no narrative input anywhere in these call signatures, which is
itself the enforcement.
"""

from datetime import date
from decimal import Decimal

from backend.enums import Unit, UrgencyStatus
from backend.materiality import (
    assess_urgency,
    price_threshold_gate,
    threshold_gate,
    timing_gate,
)
from backend.normalization import directional_only, normalize_impact
from backend.tests.conftest import make_conversion, make_driver_metadata

JULY = date(2026, 7, 8)
MARCH = date(2026, 3, 10)


def _normalized(magnitude: str, multiplier: str = "0.109756"):
    return normalize_impact(Decimal(magnitude), Unit.USD_PER_TON, make_conversion(multiplier=multiplier))


FERTILIZER_META = make_driver_metadata("20.0", "USD_PER_ACRE")
BASIS_META = make_driver_metadata("0.15", "USD_PER_BUSHEL")
JOBS_META = make_driver_metadata(None, None, default_materiality="Medium (lagged effect)")
WEATHER_META = make_driver_metadata(
    None, None, default_materiality="High during critical growth stages; directional-only"
)


def test_threshold_gate_fires_above():
    fired, reason = threshold_gate(_normalized("200"), FERTILIZER_META)  # 21.95 > 20
    assert fired and "seeded in driver_metadata" in reason


def test_threshold_gate_quiet_below():
    fired, _ = threshold_gate(_normalized("150"), FERTILIZER_META)  # 16.46 < 20
    assert not fired


def test_threshold_gate_never_fires_for_directional():
    fired, reason = threshold_gate(directional_only("no record"), FERTILIZER_META)
    assert not fired and "cannot fire" in reason


def test_price_gate_fires_above():
    fired, _ = price_threshold_gate(Decimal("0.25"), Unit.USD_PER_BUSHEL, BASIS_META)
    assert fired


def test_price_gate_quiet_below_and_unit_checked():
    fired, _ = price_threshold_gate(Decimal("0.10"), Unit.USD_PER_BUSHEL, BASIS_META)
    assert not fired
    fired, reason = price_threshold_gate(Decimal("0.25"), Unit.USD_PER_ACRE, BASIS_META)
    assert not fired and "does not match" in reason


def test_timing_gate_stage_months():
    assert timing_gate(JULY, "CORN")[0] is True          # pollination
    assert timing_gate(JULY, "SOY")[0] is False          # pod fill is August
    assert timing_gate(date(2026, 8, 5), "SOY")[0] is True
    assert timing_gate(MARCH, "CORN")[0] is False


def test_urgency_high_via_dollar_gate():
    a = assess_urgency(_normalized("200"), FERTILIZER_META, MARCH, "CORN")
    assert a.status is UrgencyStatus.HIGH
    assert any("seeded" in r for r in a.reasons)


def test_urgency_medium_when_normalized_under_gate():
    a = assess_urgency(_normalized("150"), FERTILIZER_META, MARCH, "CORN")
    assert a.status is UrgencyStatus.MEDIUM


def test_urgency_zero_impact_is_low():
    a = assess_urgency(_normalized("0"), FERTILIZER_META, MARCH, "CORN")
    assert a.status is UrgencyStatus.LOW
    assert "no exposure" in a.reasons[0]


def test_urgency_high_via_confirmed_price_move():
    a = assess_urgency(
        directional_only("no basis conversion in v1"), BASIS_META, date(2026, 9, 20), "SOY",
        confirmed_price_move=Decimal("0.25"), confirmed_price_move_unit=Unit.USD_PER_BUSHEL,
    )
    assert a.status is UrgencyStatus.HIGH


def test_urgency_medium_via_seeded_lagged_default():
    a = assess_urgency(directional_only("no rate conversion"), JOBS_META, date(2026, 6, 5), "CORN")
    assert a.status is UrgencyStatus.MEDIUM


def test_urgency_timing_gate_high_only_in_critical_stage():
    high = assess_urgency(directional_only("no yield conversion"), WEATHER_META, JULY, "CORN")
    assert high.status is UrgencyStatus.HIGH
    low = assess_urgency(directional_only("no yield conversion"), WEATHER_META, JULY, "SOY")
    assert low.status is UrgencyStatus.LOW  # soy's window is August, not July


def test_urgency_low_when_nothing_fires():
    a = assess_urgency(directional_only("nothing"), make_driver_metadata(None, None), MARCH, "CORN")
    assert a.status is UrgencyStatus.LOW
    assert a.reasons  # always carries its audit trail
