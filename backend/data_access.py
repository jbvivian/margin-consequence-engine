"""Typed read/write access to Postgres for the deterministic engine.

Every row that crosses this boundary is validated through its Pydantic model
(backend/schemas.py) — the engine never works with raw dicts. Uses psycopg
directly (not the Supabase SDK): the engine is a privileged backend process
and needs transactional writes; DATABASE_URL comes from backend.config.

No LLM anywhere in this module or anything it imports (Guardrail 2.10).
"""

from contextlib import contextmanager
from typing import Iterator, Optional
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from backend.config import settings
from backend.schemas import (
    ConversionMultiplierRead,
    CropRead,
    CropYearRead,
    DriverMetadataRead,
    DriverRead,
    EnterpriseLedgerLineRead,
    EnterpriseLedgerRead,
    LedgerAssumptionRead,
    RegionRead,
    RotationCropMemberRead,
    RotationSystemRead,
    RotationThresholdRead,
    SourceEventRead,
)


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    with psycopg.connect(settings.database_url, connect_timeout=15, row_factory=dict_row) as conn:
        yield conn


# ---------------------------------------------------------------------------
# Core lookups
# ---------------------------------------------------------------------------

def fetch_crop(conn: psycopg.Connection, code: str) -> CropRead:
    row = conn.execute("select * from crops where code = %s", (code,)).fetchone()
    if row is None:
        raise LookupError(f"crop {code!r} not found")
    return CropRead.model_validate(row)


def fetch_region(conn: psycopg.Connection, name: str, productivity_tier: str) -> RegionRead:
    row = conn.execute(
        "select * from regions where name = %s and productivity_tier = %s",
        (name, productivity_tier),
    ).fetchone()
    if row is None:
        raise LookupError(f"region {name!r}/{productivity_tier!r} not found")
    return RegionRead.model_validate(row)


def fetch_crop_year(conn: psycopg.Connection, year: int) -> CropYearRead:
    row = conn.execute("select * from crop_years where year = %s", (year,)).fetchone()
    if row is None:
        raise LookupError(f"crop year {year} not found")
    return CropYearRead.model_validate(row)


def fetch_rotation(conn: psycopg.Connection, region_id: UUID) -> RotationSystemRead:
    row = conn.execute(
        "select * from rotation_systems where region_id = %s", (region_id,)
    ).fetchone()
    if row is None:
        raise LookupError(f"no rotation system for region {region_id}")
    return RotationSystemRead.model_validate(row)


def fetch_rotation_members(conn: psycopg.Connection, rotation_id: UUID) -> list[RotationCropMemberRead]:
    rows = conn.execute(
        "select * from rotation_crop_members where rotation_id = %s", (rotation_id,)
    ).fetchall()
    return [RotationCropMemberRead.model_validate(r) for r in rows]


def fetch_rotation_thresholds(
    conn: psycopg.Connection, rotation_id: UUID, crop_year_id: UUID
) -> dict[str, RotationThresholdRead]:
    """All thresholds for a rotation/year, keyed by threshold_type."""
    rows = conn.execute(
        "select * from rotation_thresholds where rotation_id = %s and crop_year_id = %s",
        (rotation_id, crop_year_id),
    ).fetchall()
    return {r["threshold_type"]: RotationThresholdRead.model_validate(r) for r in rows}


# ---------------------------------------------------------------------------
# Ledger
# ---------------------------------------------------------------------------

def fetch_ledger(
    conn: psycopg.Connection, crop_id: UUID, region_id: UUID, crop_year_id: UUID
) -> EnterpriseLedgerRead:
    row = conn.execute(
        "select * from enterprise_ledgers where crop_id=%s and region_id=%s and crop_year_id=%s",
        (crop_id, region_id, crop_year_id),
    ).fetchone()
    if row is None:
        raise LookupError("enterprise ledger not found for crop/region/year")
    return EnterpriseLedgerRead.model_validate(row)


def fetch_ledger_lines(conn: psycopg.Connection, ledger_id: UUID) -> list[EnterpriseLedgerLineRead]:
    rows = conn.execute(
        "select * from enterprise_ledger_lines where ledger_id = %s order by category",
        (ledger_id,),
    ).fetchall()
    return [EnterpriseLedgerLineRead.model_validate(r) for r in rows]


def fetch_ledger_assumptions(conn: psycopg.Connection, ledger_id: UUID) -> dict[str, LedgerAssumptionRead]:
    """Assumptions keyed by assumption_type."""
    rows = conn.execute(
        "select * from ledger_assumptions where ledger_id = %s", (ledger_id,)
    ).fetchall()
    return {r["assumption_type"]: LedgerAssumptionRead.model_validate(r) for r in rows}


# ---------------------------------------------------------------------------
# Drivers & conversions
# ---------------------------------------------------------------------------

def fetch_driver(conn: psycopg.Connection, name: str) -> DriverRead:
    row = conn.execute("select * from drivers where name = %s", (name,)).fetchone()
    if row is None:
        raise LookupError(f"driver {name!r} not found")
    return DriverRead.model_validate(row)


def fetch_driver_by_id(conn: psycopg.Connection, driver_id: UUID) -> DriverRead:
    row = conn.execute("select * from drivers where id = %s", (driver_id,)).fetchone()
    if row is None:
        raise LookupError(f"driver {driver_id} not found")
    return DriverRead.model_validate(row)


def fetch_driver_metadata(conn: psycopg.Connection, driver_id: UUID) -> Optional[DriverMetadataRead]:
    row = conn.execute(
        "select * from driver_metadata where driver_id = %s", (driver_id,)
    ).fetchone()
    return DriverMetadataRead.model_validate(row) if row else None


def fetch_crop_critical_months(
    conn: psycopg.Connection, crop_id: UUID, region_id: UUID, crop_year_id: UUID
) -> frozenset[int]:
    """Months a crop is in a yield-critical growth stage (crop_critical_stages).

    Empty set is a valid answer (no critical window recorded) — the timing
    gate simply never fires, which is the correct deterministic behavior.
    """
    rows = conn.execute(
        """select month from crop_critical_stages
           where crop_id=%s and region_id=%s and crop_year_id=%s""",
        (crop_id, region_id, crop_year_id),
    ).fetchall()
    return frozenset(r["month"] for r in rows)


def fetch_conversion(
    conn: psycopg.Connection,
    driver_id: UUID,
    crop_id: UUID,
    region_id: UUID,
    crop_year_id: UUID,
) -> Optional[ConversionMultiplierRead]:
    """The conversion record for (driver, crop, region, crop year), or None.

    None is a meaningful result, not an error: it is what forces the engine
    into Directional Pressure Only (Guardrail 2.8/2.9). Absence must flow
    through normalization.py — never be papered over here.
    """
    row = conn.execute(
        """select * from conversion_multipliers
           where driver_id=%s and crop_id=%s and region_id=%s and crop_year_id=%s""",
        (driver_id, crop_id, region_id, crop_year_id),
    ).fetchone()
    return ConversionMultiplierRead.model_validate(row) if row else None


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def fetch_event(conn: psycopg.Connection, event_id: UUID) -> SourceEventRead:
    row = conn.execute("select * from source_events where id = %s", (event_id,)).fetchone()
    if row is None:
        raise LookupError(f"source event {event_id} not found")
    return SourceEventRead.model_validate(row)


def fetch_event_by_headline(conn: psycopg.Connection, headline_prefix: str) -> SourceEventRead:
    row = conn.execute(
        "select * from source_events where headline like %s order by created_at limit 1",
        (headline_prefix + "%",),
    ).fetchone()
    if row is None:
        raise LookupError(f"no source event with headline starting {headline_prefix!r}")
    return SourceEventRead.model_validate(row)
