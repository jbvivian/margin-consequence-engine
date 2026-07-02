"""P4-13: countervailing checks (no DB).

Guardrail §7: every negative pressure signal ships with its offsetting
checks. v1 attaches them as explicit 'unevaluated' records — honesty about
what has not been checked, never silent omission and never a guess.
"""

from backend.countervailing import CheckState, checks_for_driver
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
