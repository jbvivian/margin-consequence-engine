"""P4-12: snapshot writer against the live DB — golden baseline, upsert
semantics, shock application, and the rotation effects the normalized
fixtures promise (TEST_SCENARIOS rule 4).
"""

from datetime import date
from decimal import Decimal

import pytest

pytest.importorskip("psycopg")  # L12: keep `-m "not db"` collection working without the DB stack

from backend import data_access as da
from backend.enums import Direction, Unit, UrgencyStatus
from backend.event_processor import process_event
from backend.snapshot_writer import write_snapshots
from backend.tests.conftest import TEST_SNAPSHOT_DATES, load_fixture

pytestmark = pytest.mark.db


# BASELINE_DATE deliberately uses a TEST_SNAPSHOT_DATES entry, NOT a real
# calendar date like 2026-07-01: this test's golden numbers assume ONLY the
# seeded ledger assumption feeds smoothed_price, with no real cash-bid data
# to interfere. Phase 6 ingestion now writes real observations for real
# dates — a hardcoded real date would silently start reflecting live market
# prices instead of the fixture's golden numbers the moment ingestion ran
# for it (this happened once, discovered when Phase 6 first ran against
# live keys: the original 2026-07-01 date is now legitimately live data,
# not a fixture — its numbers changed, correctly, and are not "wrong").
# clean_processing already wipes every TEST_SNAPSHOT_DATES entry before and
# after each test, so this date can never collide with anything real.
BASELINE_DATE = TEST_SNAPSHOT_DATES[1]
SHOCK_DATE = TEST_SNAPSHOT_DATES[0]

GOLDEN = {
    "CORN": dict(revenue="1024.25", operating="652.00", capital_base="615.00",
                 total="1135.00", ret="-110.75", buffer="372.25",
                 roi="-0.1801", pivot="0.33"),
    "SOY": dict(revenue="790.40", operating="342.00", capital_base="309.00",
                total="821.00", ret="-30.60", buffer="448.40",
                roi="-0.0990", pivot="-1.05"),
}


@pytest.fixture
def seeded_price_only(monkeypatch):
    """Force snapshot_writer's smoothing waterfall to always fall back to the
    seeded ledger assumption, regardless of how much real market data Phase 6
    ingestion has since written. Golden-number tests need a price source that
    is fixed forever, not "whatever's real as of whenever this test happens
    to run" — and no snapshot_date is safe from that on its own, since the
    waterfall carries the last-known real price FORWARD to any later date
    (correct behavior for the engine; a trap for a naive "pick a future test
    date" fix, which is what broke this file the first time)."""
    import backend.snapshot_writer as sw_module
    monkeypatch.setattr(sw_module, "get_smoothed_price", lambda conn, name, as_of: None)


def _process(fixture_name):
    fx = load_fixture(fixture_name)
    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
    sig = fx["signal"]
    result = process_event(
        event.id,
        magnitude=Decimal(sig["magnitude"]) if sig["magnitude"] else None,
        magnitude_unit=Unit(sig["unit"]) if sig["unit"] else None,
        signal_direction=Direction(sig["direction"]),
        crop_scope=fx.get("crop_scope"),
        reprocess_seed=True,
    )
    urgencies = {s.crop_code: s.urgency.status for s in result.crop_summaries}
    return fx, event, urgencies


def test_baseline_matches_golden_numbers(clean_processing, seeded_price_only):
    run = write_snapshots(BASELINE_DATE, 2026)
    for code, snap in (("CORN", run.corn_snapshot), ("SOY", run.soy_snapshot)):
        g = GOLDEN[code]
        assert snap.expected_revenue_per_acre == Decimal(g["revenue"])
        assert snap.operating_cost_per_acre == Decimal(g["operating"])
        assert snap.operating_capital_base == Decimal(g["capital_base"])
        assert snap.total_cost_per_acre == Decimal(g["total"])
        assert snap.expected_return_per_acre == Decimal(g["ret"])
        assert snap.margin_buffer == Decimal(g["buffer"])
        assert snap.return_on_operating_capital == Decimal(g["roi"])
        assert snap.pivot_distance == Decimal(g["pivot"])
        assert snap.urgency_status is UrgencyStatus.NONE
        assert snap.confidence.value == "Seeded demo data"   # honest labeling
    rot = run.rotation_snapshot
    assert rot.raw_return_spread == Decimal("-80.15")
    assert rot.roi_spread == Decimal("-0.0811")
    assert rot.rotation_posture.value == "soy_favored"
    assert rot.soy_corn_price_ratio == Decimal("2.447")
    assert rot.ratio_divergence_flag is True
    assert rot.risk_adjusted_rotation_posture == "soy_favored (3-0: soy on margin, capital efficiency, buffer)"
    assert rot.margin_buffer_spread == Decimal("-76.15")   # M9: its own column
    assert rot.rotation_materiality_delta is None          # M9: reserved, not the buffer spread


def test_upsert_one_row_per_date(clean_processing):
    write_snapshots(SHOCK_DATE, 2026)
    write_snapshots(SHOCK_DATE, 2026)   # rerun same date: update, not duplicate
    with da.get_conn() as conn:
        n_crop = conn.execute(
            "select count(*) from crop_margin_snapshots where snapshot_date=%s", (SHOCK_DATE,)
        ).fetchone()["count"]
        n_rot = conn.execute(
            "select count(*) from rotation_margin_snapshots where snapshot_date=%s", (SHOCK_DATE,)
        ).fetchone()["count"]
    assert (n_crop, n_rot) == (2, 1)


def test_nitrogen_shock_rotation_effect_toward_soy(clean_processing, seeded_price_only):
    fx, event, urgencies = _process("nitrogen_shock")
    run = write_snapshots(SHOCK_DATE, 2026, apply_event_ids=[event.id], urgency_by_crop=urgencies)
    assert run.corn_snapshot.expected_return_per_acre == Decimal("-132.70")  # -110.75 - 21.95
    assert run.soy_snapshot.expected_return_per_acre == Decimal("-30.60")    # untouched
    assert run.corn_snapshot.urgency_status is UrgencyStatus.HIGH
    assert run.soy_snapshot.urgency_status is UrgencyStatus.LOW
    delta = run.rotation_snapshot.raw_return_spread - Decimal("-80.15")
    assert delta == Decimal("-21.95")                                        # toward soy
    assert fx["expected"]["rotation_effect"] == "toward_soy"


def test_trade_shock_rotation_effect_toward_corn(clean_processing, seeded_price_only):
    fx, event, urgencies = _process("soybean_trade_shock")
    run = write_snapshots(SHOCK_DATE, 2026, apply_event_ids=[event.id], urgency_by_crop=urgencies)
    assert run.soy_snapshot.expected_return_per_acre == Decimal("-76.20")    # -30.60 - 45.60
    assert run.corn_snapshot.expected_return_per_acre == Decimal("-110.75")  # untouched
    delta = run.rotation_snapshot.raw_return_spread - Decimal("-80.15")
    assert delta == Decimal("45.60")                                         # toward corn
    assert fx["expected"]["rotation_effect"] == "toward_corn"


def test_diesel_spike_rotation_effect_neutral(clean_processing, seeded_price_only):
    fx, event, urgencies = _process("diesel_spike")
    run = write_snapshots(SHOCK_DATE, 2026, apply_event_ids=[event.id], urgency_by_crop=urgencies)
    assert run.corn_snapshot.expected_return_per_acre == Decimal("-122.75")  # -12.00
    assert run.soy_snapshot.expected_return_per_acre == Decimal("-39.60")    # -9.00
    delta = run.rotation_snapshot.raw_return_spread - Decimal("-80.15")
    assert delta == Decimal("-3.00")
    assert abs(delta) <= Decimal("10.0")                                     # inside neutral band
    assert fx["expected"]["rotation_effect"] == "neutral"


def test_directional_fixture_changes_nothing(clean_processing, seeded_price_only):
    """Rule 4 for directional-only fixtures: no dollar figures exist, so the
    margin map must not move at all (Guardrail 2.6 — a signal is not
    automatically a change in the margin map)."""
    fx, event, urgencies = _process("river_disruption")
    run = write_snapshots(SHOCK_DATE, 2026, apply_event_ids=[event.id], urgency_by_crop=urgencies)
    assert run.corn_snapshot.expected_return_per_acre == Decimal("-110.75")
    assert run.soy_snapshot.expected_return_per_acre == Decimal("-30.60")
    assert run.rotation_snapshot.raw_return_spread == Decimal("-80.15")
    # ... while urgency still reflects the confirmed >$0.15/bu basis move:
    assert run.corn_snapshot.urgency_status is UrgencyStatus.HIGH
    assert run.soy_snapshot.urgency_status is UrgencyStatus.HIGH
    assert fx["expected"]["rotation_effect"] == "no_change"


def test_unknown_crop_year_refuses(clean_processing):
    with pytest.raises(LookupError, match="crop year 2027 not found"):
        write_snapshots(SHOCK_DATE, 2027)


def test_missing_thresholds_refuse_to_run(clean_processing, monkeypatch):
    # Simulate a rotation whose thresholds were never seeded: the engine must
    # refuse rather than fall back to a hardcoded default.
    import backend.data_access as da_module
    monkeypatch.setattr(da_module, "fetch_rotation_thresholds", lambda conn, r, y: {})
    with pytest.raises(LookupError, match="thresholds are data, not code"):
        write_snapshots(SHOCK_DATE, 2026)
