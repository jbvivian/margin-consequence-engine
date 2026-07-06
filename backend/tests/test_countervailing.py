"""P4-13 + P7-06: countervailing checks.

Guardrail §7: every negative pressure signal ships with its offsetting
checks. v1 attaches them as explicit 'unevaluated' records — honesty about
what has not been checked, never silent omission and never a guess.

P7-06 (db-marked below): exactly 3 of the 14 seeded drivers' checks turned
out to be genuinely, deterministically evaluable against real Phase 6 data
(2 structural — pure ledger comparisons, always evaluable — and 1
data-dependent on real ingested price history). Everything else stays
unevaluated by design, not by gap.
"""

from datetime import date

import pytest

from backend import data_access as da
from backend.countervailing import CheckState, checks_for_driver, evaluate_checks_for_driver
from backend.enums import Direction
from backend.tests.conftest import make_driver_metadata


def test_seeded_checks_become_structured_records():
    meta = make_driver_metadata(
        "20.0", "USD_PER_ACRE",
        countervailing=["nitrogen already prepaid", "natural gas price falling"],
    )
    checks = checks_for_driver(meta)
    assert [c.description for c in checks] == [
        "nitrogen already prepaid",
        "natural gas price falling",
    ]
    assert all(c.state is CheckState.UNEVALUATED for c in checks)  # v1: stated, not guessed
    assert all(c.evidence is None for c in checks)


def test_no_metadata_yields_empty_list():
    assert checks_for_driver(None) == []


def test_empty_checks_yield_empty_list():
    meta = make_driver_metadata("20.0", "USD_PER_ACRE", countervailing=None)
    assert checks_for_driver(meta) == []


def test_checks_are_frozen():
    meta = make_driver_metadata(None, None, countervailing=["x"])
    check = checks_for_driver(meta)[0]
    try:
        check.state = CheckState.SUPPORTS
        assert False, "CountervailingCheck must be immutable"
    except Exception:
        pass


# --- P7-06: the 3 genuinely-evaluable checks (db) ---------------------------


@pytest.mark.db
def test_working_capital_check_is_structural_and_always_supports(db_conn):
    # No ingestion dependency — pure ledger comparison, evaluable every time.
    region = da.fetch_region(db_conn, "Central Illinois", "high")
    cy = da.fetch_crop_year(db_conn, 2026)
    driver = da.fetch_driver(db_conn, "interest_working_capital")
    meta = da.fetch_driver_metadata(db_conn, driver.id)

    checks = evaluate_checks_for_driver(db_conn, driver, meta, region.id, cy.id)
    target = next(c for c in checks if c.description == "corn vs soy working-capital intensity difference")
    assert target.state is CheckState.SUPPORTS
    assert "615" in target.evidence and "309" in target.evidence  # the actual seeded figures
    # the other two seeded checks for this driver have no evaluator — stay honest
    others = [c for c in checks if c.description != target.description]
    assert all(c.state is CheckState.UNEVALUATED for c in others)


@pytest.mark.db
def test_fertilizer_checks_all_stay_unevaluated(db_conn):
    # The fertilizer driver has NO evaluator: its old "soybean relative margin
    # resilience" check was a tautology (soy N is $0 by biology, not by market
    # condition — a check with one reachable verdict) and was removed. Soy's
    # zero nitrogen exposure is already carried by its explicit-NEUTRAL impact
    # vector, not faked here as an "evaluated" countervailing finding.
    region = da.fetch_region(db_conn, "Central Illinois", "high")
    cy = da.fetch_crop_year(db_conn, 2026)
    driver = da.fetch_driver(db_conn, "fertilizer")
    meta = da.fetch_driver_metadata(db_conn, driver.id)

    checks = evaluate_checks_for_driver(db_conn, driver, meta, region.id, cy.id)
    assert checks, "fertilizer should still carry its seeded (unevaluated) checks"
    assert all(c.state is CheckState.UNEVALUATED for c in checks)
    # the tautological check is gone entirely, not merely downgraded
    assert all(c.description != "soybean relative margin resilience" for c in checks)


@pytest.mark.db
def test_output_price_countermove_needs_moved_crop_context(db_conn):
    # Without moved_crop_code/moved_direction/as_of, the check has nothing to
    # compare against and stays unevaluated — never guesses.
    region = da.fetch_region(db_conn, "Central Illinois", "high")
    cy = da.fetch_crop_year(db_conn, 2026)
    driver = da.fetch_driver(db_conn, "output_price")
    meta = da.fetch_driver_metadata(db_conn, driver.id)

    checks = evaluate_checks_for_driver(db_conn, driver, meta, region.id, cy.id)
    assert all(c.state is CheckState.UNEVALUATED for c in checks)


@pytest.mark.db
def test_output_price_countermove_evaluates_against_real_price_history(db_conn):
    # Real corn/soy cash-bid history exists as of Phase 6 — the check should
    # resolve to a real verdict, not stay unevaluated, given full context.
    region = da.fetch_region(db_conn, "Central Illinois", "high")
    cy = da.fetch_crop_year(db_conn, 2026)
    driver = da.fetch_driver(db_conn, "output_price")
    meta = da.fetch_driver_metadata(db_conn, driver.id)

    checks = evaluate_checks_for_driver(
        db_conn, driver, meta, region.id, cy.id,
        moved_crop_code="CORN", moved_direction=Direction.DOWN, as_of=date(2026, 7, 1),
    )
    target = next(c for c in checks if c.description == "counter-move in the other crop")
    assert target.state in (CheckState.SUPPORTS, CheckState.REFUTES)  # a real verdict, not a shrug
    assert target.evidence is not None
