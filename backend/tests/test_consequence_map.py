"""P7-07: consequence map assembly (pure functions, no DB)."""

import pytest

from backend.consequence_map import (
    consequence_type_for_driver,
    recommended_action_for_urgency,
    time_horizon_for_lag,
)
from backend.enums import ConsequenceType, DriverCategory, UrgencyStatus
from backend.tests.conftest import make_driver_metadata


def make_driver(name: str, category: str):
    from datetime import datetime
    from uuid import uuid4

    from backend.schemas import DriverRead

    return DriverRead(id=uuid4(), name=name, category=category, created_at=datetime.now())


def test_consequence_type_mapping_is_explicit():
    assert consequence_type_for_driver(make_driver("fertilizer", "input_cost")) is ConsequenceType.INPUT_COST_PRESSURE
    assert consequence_type_for_driver(make_driver("interest_working_capital", "capital_cost")) is ConsequenceType.WORKING_CAPITAL_PRESSURE
    assert consequence_type_for_driver(make_driver("weather_yield", "production_risk")) is ConsequenceType.YIELD_RISK
    assert consequence_type_for_driver(make_driver("trade_exports", "output_price")) is ConsequenceType.DEMAND_SHIFT
    assert consequence_type_for_driver(make_driver("basis", "output_price")) is ConsequenceType.BASIS_MOVEMENT
    assert consequence_type_for_driver(make_driver("river_logistics", "output_price")) is ConsequenceType.LOGISTICS_DISRUPTION


def test_unknown_driver_fails_loudly_not_a_guess():
    with pytest.raises(KeyError, match="no consequence_type mapping"):
        consequence_type_for_driver(make_driver("some_new_driver_nobody_mapped", "input_cost"))


def test_time_horizon_bucketing_boundaries():
    assert time_horizon_for_lag(0) == "immediate"
    assert time_horizon_for_lag(7) == "immediate"
    assert time_horizon_for_lag(8) == "short-term"
    assert time_horizon_for_lag(30) == "short-term"
    assert time_horizon_for_lag(31) == "medium-term"
    assert time_horizon_for_lag(90) == "medium-term"
    assert time_horizon_for_lag(91) == "long-term"
    assert time_horizon_for_lag(365) == "long-term"
    assert time_horizon_for_lag(None) == "unspecified"


def test_recommended_action_not_affected_overrides_urgency():
    # Even a HIGH-urgency-shaped call must say "not exposed" when affected=False.
    assert "not exposed" in recommended_action_for_urgency(UrgencyStatus.HIGH, affected=False)


def test_recommended_action_by_urgency_when_affected():
    high = recommended_action_for_urgency(UrgencyStatus.HIGH, affected=True)
    medium = recommended_action_for_urgency(UrgencyStatus.MEDIUM, affected=True)
    low = recommended_action_for_urgency(UrgencyStatus.LOW, affected=True)
    assert "immediately" in high.lower()
    assert "monitor" in medium.lower()
    assert "no immediate action" in low.lower()
    assert high != medium != low  # three genuinely distinct templates
