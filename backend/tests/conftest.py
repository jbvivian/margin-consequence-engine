"""Shared pytest fixtures.

Two tiers of tests:
- Pure unit tests (engine, normalization, materiality, countervailing): no DB,
  no network — construct Pydantic models directly.
- DB integration tests (event processing, snapshot writer): run against the
  live Supabase Postgres in .env. They are marked `db`, clean up after
  themselves, and only ever touch seed events (is_seed=true), reprocessable by
  design, and test-only snapshot dates (TEST_SNAPSHOT_DATES).

Run: python3 -m pytest backend/tests  (from the repo root)
Skip DB tier: python3 -m pytest backend/tests -m "not db"
"""

import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

FIXTURES_DIR = REPO_ROOT / "backend" / "fixtures"

# Snapshot dates reserved for tests — never legitimate engine output dates.
TEST_SNAPSHOT_DATES = (date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3))


def load_fixture(name: str) -> dict:
    with open(FIXTURES_DIR / f"{name}.json") as f:
        return json.load(f)


ALL_FIXTURE_NAMES = sorted(p.stem for p in FIXTURES_DIR.glob("*.json"))


def pytest_configure(config):
    config.addinivalue_line("markers", "db: integration test against the live database")


@pytest.fixture(scope="session")
def db_available():
    try:
        from backend import data_access as da
        with da.get_conn() as conn:
            conn.execute("select 1")
        return True
    except Exception as e:  # pragma: no cover
        pytest.skip(f"database unavailable: {e}")


@pytest.fixture
def db_conn(db_available):
    from backend import data_access as da
    with da.get_conn() as conn:
        yield conn


@pytest.fixture
def clean_processing(db_available):
    """Guarantee seed-event processing rows and test snapshots are absent
    before AND after a DB test, regardless of pass/fail."""
    from backend import data_access as da

    def _purge():
        with da.get_conn() as conn:
            # consequence_maps does NOT cascade from event_driver_impacts (its
            # only FK is to source_events — the crop_id=NULL rotation rollup
            # has no single event_driver_impact to hang off) — must be purged
            # explicitly or it silently accumulates 3 orphaned rows per test
            # run, forever, across every future test suite run (found by
            # running process_event's reprocess path twice and watching the
            # count double instead of staying put).
            conn.execute(
                "delete from consequence_maps where event_id in "
                "(select id from source_events where is_seed)"
            )
            conn.execute(
                "delete from event_driver_impacts where event_id in "
                "(select id from source_events where is_seed)"
            )
            conn.execute(
                "delete from crop_margin_snapshots where snapshot_date = any(%s)",
                (list(TEST_SNAPSHOT_DATES),),
            )
            conn.execute(
                "delete from rotation_margin_snapshots where snapshot_date = any(%s)",
                (list(TEST_SNAPSHOT_DATES),),
            )
            conn.commit()

    _purge()
    yield
    _purge()


# ---------------------------------------------------------------------------
# Builders for pure unit tests
# ---------------------------------------------------------------------------

def make_ledger_line(
    category: str,
    amount: str,
    line_type: str = "cost",
    cost_class: str | None = "operating",
    include_in_metrics: bool = True,
):
    from backend.schemas import EnterpriseLedgerLineRead

    return EnterpriseLedgerLineRead(
        id=uuid4(),
        ledger_id=uuid4(),
        line_type=line_type,
        category=category,
        cost_class=cost_class,
        unit="USD_PER_ACRE",
        amount_per_acre=Decimal(amount),
        include_in_metrics=include_in_metrics,
        created_at=datetime.now(),
    )


def make_conversion(
    multiplier: str | None = "0.109756",
    unit_from: str = "USD_PER_TON",
    unit_to: str = "USD_PER_ACRE",
    method: str | None = "linear",
    formula: str | None = None,
    confidence: str = "Medium confidence",
    crop_year_id=None,
):
    from backend.schemas import ConversionMultiplierRead

    # driver/crop/region/ledger_line/crop_year are required (M7). Tests that
    # care about crop-year staleness pass crop_year_id explicitly; others get a
    # random one (the staleness check only fires when the caller supplies a
    # crop_year_id to compare against).
    return ConversionMultiplierRead(
        id=uuid4(),
        driver_id=uuid4(),
        crop_id=uuid4(),
        region_id=uuid4(),
        ledger_line_category="nitrogen",
        unit_from=unit_from,
        unit_to=unit_to,
        multiplier=Decimal(multiplier) if multiplier is not None else None,
        method=method,
        formula=formula,
        source="test",
        crop_year_id=crop_year_id or uuid4(),
        confidence=confidence,
        created_at=datetime.now(),
    )


def make_driver_metadata(
    threshold: str | None,
    threshold_unit: str | None,
    default_materiality: str | None = None,
    countervailing: list | None = None,
    is_production_risk: bool = False,
    default_urgency: str | None = None,
):
    from backend.schemas import DriverMetadataRead

    return DriverMetadataRead(
        id=uuid4(),
        driver_id=uuid4(),
        materiality_threshold=Decimal(threshold) if threshold else None,
        materiality_threshold_unit=threshold_unit,
        default_materiality=default_materiality,
        is_production_risk=is_production_risk,
        default_urgency=default_urgency,
        countervailing_checks=countervailing,
        created_at=datetime.now(),
    )
