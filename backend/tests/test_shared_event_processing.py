"""P4-11: the seven TEST_SCENARIOS fixtures, executed end-to-end (DB).

Each fixture drives the real pipeline against the live database and asserts
the six "what passing means" rules from TEST_SCENARIOS.md:
  1. exactly one source_event and ONE event_driver_impacts record
  2. two distinct crop_driver_impact_vectors (one per crop)
  3. per-crop direction (and magnitude where normalized) match the table
  4. rotation effect matches (asserted in test_snapshot_writer.py for the
     normalized fixtures — dollar effects; directional fixtures assert
     no-change here via the absence of any dollar figure)
  5. the urgency gate fires only when the stated threshold is crossed
  6. no dollar-precision impact exists without a valid conversion record
"""

from decimal import Decimal

import pytest

pytest.importorskip("psycopg")  # L12: keep `-m "not db"` collection working without the DB stack

from backend import data_access as da
from backend.enums import Direction, Unit
from backend.event_processor import AlreadyProcessedError, process_event
from backend.tests.conftest import ALL_FIXTURE_NAMES, load_fixture

pytestmark = pytest.mark.db


def _signal(fx, magnitude_override=None):
    sig = fx["signal"]
    magnitude = magnitude_override if magnitude_override is not None else sig["magnitude"]
    return dict(
        magnitude=Decimal(magnitude) if magnitude is not None else None,
        magnitude_unit=Unit(sig["unit"]) if sig["unit"] else None,
        signal_direction=Direction(sig["direction"]),
        crop_scope=fx.get("crop_scope"),
    )


def _run(fx, magnitude_override=None):
    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
    return event, process_event(event.id, reprocess_seed=True, **_signal(fx, magnitude_override))


@pytest.mark.parametrize("name", ALL_FIXTURE_NAMES)
def test_fixture_passes_all_rules(name, clean_processing):
    fx = load_fixture(name)
    event, result = _run(fx)

    # Rule 1: one event, ONE impact record
    with da.get_conn() as conn:
        impacts = conn.execute(
            "select count(*) from event_driver_impacts where event_id=%s", (event.id,)
        ).fetchone()["count"]
        vectors = conn.execute(
            "select * from crop_driver_impact_vectors where event_id=%s", (event.id,)
        ).fetchall()
    assert impacts == 1, "shared event must be processed exactly once"

    # Rule 2: two distinct per-crop vectors from that single impact
    assert len(vectors) == 2
    assert len({v["crop_id"] for v in vectors}) == 2
    assert len(result.crop_summaries) == 2

    # Rules 3, 5, 6 per crop
    for crop_key in ("corn", "soy"):
        expected = fx["expected"][crop_key]
        s = next(x for x in result.crop_summaries if x.crop_code == crop_key.upper())
        v = s.vector

        assert v.direction.value == expected["margin_direction"], (
            f"{name}/{crop_key}: direction {v.direction.value} != {expected['margin_direction']}"
        )
        if expected["normalized"]:
            assert v.normalized_impact == Decimal(expected["usd_per_acre"])
            # Rule 6: a dollar figure requires its conversion audit path
            assert v.conversion_multiplier_id is not None
            assert not v.is_directional_only
        else:
            assert v.normalized_impact is None, (
                f"{name}/{crop_key}: dollar figure without defensible normalization"
            )
            assert v.is_directional_only == expected.get("directional_only", False)
        assert s.urgency.status.value == expected["urgency"], (
            f"{name}/{crop_key}: urgency {s.urgency.status.value} != {expected['urgency']} "
            f"(reasons: {s.urgency.reasons})"
        )
        assert s.urgency.reasons  # audit trail always present

    # Countervailing checks attached for pressure signals (Guardrail 7)
    assert result.countervailing_checks or fx["driver"] in ("output_price",)


@pytest.mark.parametrize(
    "name",
    [n for n in ALL_FIXTURE_NAMES if load_fixture(n).get("below_gate")],
)
def test_urgency_gate_quiet_below_threshold(name, clean_processing):
    """Rule 5's other half: the SAME event with a sub-threshold magnitude must
    NOT fire High — proof the gate reads the seeded threshold, not the
    fixture's dramatic narrative."""
    fx = load_fixture(name)
    below = fx["below_gate"]
    _, result = _run(fx, magnitude_override=below["magnitude"])

    corn = next(x for x in result.crop_summaries if x.crop_code == "CORN")
    expected = below["expected"]["corn"]
    assert corn.urgency.status.value == expected["urgency"]
    assert corn.urgency.status.value != "High"
    if "usd_per_acre" in expected:
        assert corn.vector.normalized_impact == Decimal(expected["usd_per_acre"])


def test_reprocessing_is_rejected(clean_processing):
    fx = load_fixture("nitrogen_shock")
    event, _ = _run(fx)
    with pytest.raises(AlreadyProcessedError, match="Guardrail 2.7"):
        process_event(event.id, **_signal(fx))  # no reprocess_seed


def test_negative_magnitude_is_rejected(clean_processing):
    # H2: magnitude is an unsigned size; a signed-negative entry would
    # double-negate downstream (a price-down event raising a return).
    fx = load_fixture("nitrogen_shock")
    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
    with pytest.raises(ValueError, match="unsigned size"):
        process_event(event.id, Decimal("-200"), Unit.USD_PER_TON, Direction.UP,
                      reprocess_seed=True)


def test_magnitude_without_unit_is_rejected(clean_processing):
    # L11: magnitude and unit are all-or-nothing.
    fx = load_fixture("nitrogen_shock")
    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
    with pytest.raises(ValueError, match="together or both omitted"):
        process_event(event.id, Decimal("200"), None, Direction.UP, reprocess_seed=True)


def test_crop_scope_yields_manual_confidence_neutral(clean_processing):
    fx = load_fixture("soybean_trade_shock")
    _, result = _run(fx)
    corn = next(x for x in result.crop_summaries if x.crop_code == "CORN")
    assert corn.vector.direction is Direction.NEUTRAL
    assert corn.vector.confidence.value == "Manual input"   # entry-time judgment
    assert "scope excludes CORN" in corn.normalization.reason


def test_structural_neutral_is_high_confidence(clean_processing):
    fx = load_fixture("ethanol_demand_weakness")
    _, result = _run(fx)
    soy = next(x for x in result.crop_summaries if x.crop_code == "SOY")
    assert soy.vector.direction is Direction.NEUTRAL
    assert soy.vector.confidence.value == "High confidence"  # structural fact


def test_zero_exposure_neutral_names_the_ledger_line(clean_processing):
    fx = load_fixture("nitrogen_shock")
    _, result = _run(fx)
    soy = next(x for x in result.crop_summaries if x.crop_code == "SOY")
    assert soy.vector.direction is Direction.NEUTRAL
    assert "nitrogen" in soy.normalization.reason
    assert "zero structural exposure" in soy.normalization.reason


# --- P7-07: consequence maps -------------------------------------------------


def test_processing_produces_three_consequence_maps(clean_processing):
    """2 per-crop + 1 rotation-level rollup (crop_id NULL), every time."""
    fx = load_fixture("nitrogen_shock")
    _, result = _run(fx)
    assert len(result.consequence_maps) == 3
    crop_ids = [cm.crop_id for cm in result.consequence_maps]
    assert crop_ids.count(None) == 1          # exactly one rollup
    assert len([c for c in crop_ids if c is not None]) == 2  # exactly two per-crop
    assert len(set(c for c in crop_ids if c is not None)) == 2  # distinct crops


def test_nitrogen_shock_consequence_maps_match_test_scenarios(clean_processing):
    fx = load_fixture("nitrogen_shock")
    _, result = _run(fx)
    with da.get_conn() as conn:
        corn_id = da.fetch_crop(conn, "CORN").id
        soy_id = da.fetch_crop(conn, "SOY").id

    corn_cm = next(cm for cm in result.consequence_maps if cm.crop_id == corn_id)
    soy_cm = next(cm for cm in result.consequence_maps if cm.crop_id == soy_id)
    rollup_cm = next(cm for cm in result.consequence_maps if cm.crop_id is None)

    assert corn_cm.consequence_type.value == "input_cost_pressure"
    assert corn_cm.direction == "down"
    assert corn_cm.severity == "High"
    assert "immediately" in corn_cm.recommended_action.lower()

    assert soy_cm.direction == "neutral"
    assert soy_cm.severity == "Low"
    assert "not exposed" in soy_cm.recommended_action.lower()

    assert rollup_cm.consequence_type.value == "rotation_acreage_incentive"
    assert rollup_cm.direction == "toward_soy"  # TEST_SCENARIOS: "Soy favored"


def test_soybean_trade_shock_rollup_is_toward_corn(clean_processing):
    fx = load_fixture("soybean_trade_shock")
    _, result = _run(fx)
    rollup = next(cm for cm in result.consequence_maps if cm.crop_id is None)
    assert rollup.direction == "toward_corn"  # TEST_SCENARIOS: "Corn favored"


def test_july_drought_risk_rollup_is_toward_soy(clean_processing):
    # Corn hits its critical stage (pollination, July) and soy doesn't
    # (pod fill, August) — the timing gate should tilt the rollup toward soy.
    fx = load_fixture("july_drought_risk")
    _, result = _run(fx)
    with da.get_conn() as conn:
        corn_id = da.fetch_crop(conn, "CORN").id
        soy_id = da.fetch_crop(conn, "SOY").id
    corn_cm = next(cm for cm in result.consequence_maps if cm.crop_id == corn_id)
    soy_cm = next(cm for cm in result.consequence_maps if cm.crop_id == soy_id)
    rollup = next(cm for cm in result.consequence_maps if cm.crop_id is None)
    assert corn_cm.severity == "High"
    assert soy_cm.severity == "Low"
    assert rollup.direction == "toward_soy"


def test_reprocessing_replaces_consequence_maps_not_duplicates(clean_processing):
    """Regression test for a real bug found while building this: consequence_maps
    has no FK cascade from event_driver_impacts (only from source_events — the
    rollup row has no single event_driver_impact to hang off), so the
    reprocess-seed cleanup path must delete old consequence_maps explicitly.
    Before the fix, three reprocesses of the same event left 9 rows instead
    of 3."""
    fx = load_fixture("nitrogen_shock")
    _, result1 = _run(fx)
    assert len(result1.consequence_maps) == 3

    _, result2 = _run(fx)  # reprocess_seed=True inside _run
    assert len(result2.consequence_maps) == 3

    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
        n = conn.execute(
            "select count(*) from consequence_maps where event_id=%s", (event.id,)
        ).fetchone()["count"]
    assert n == 3, f"expected 3 consequence_maps after reprocessing, found {n} (orphan bug)"
