"""Shared helpers for ingestion workers.

Every worker in this package writes ONLY to price_series and
price_observations — raw, as-observed data (Guardrail 2.3). None of them
compute a derived metric, a margin impact, or an urgency; that is
derived_metrics.py and the engine's job, never the ingestion layer's.

insert_observation is deliberately insert-only with ON CONFLICT DO NOTHING:
price_observations is append-only (enforced again by a DB trigger — this is
belt-and-suspenders, not the only guard). If a value is ever wrong, the fix is
a new observation or a manual data-quality process, never an UPDATE from a
re-run ingestion script.
"""

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

import psycopg

from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.schemas import PriceObservationRead, PriceSeriesRead


def get_or_create_series(
    conn: psycopg.Connection,
    name: str,
    series_type: SeriesType,
    unit: Unit,
    source: str,
    frequency: Optional[str] = None,
    crop_id: Optional[UUID] = None,
    region_id: Optional[UUID] = None,
    description: Optional[str] = None,
) -> PriceSeriesRead:
    row = conn.execute("select * from price_series where name = %s", (name,)).fetchone()
    if row:
        return PriceSeriesRead.model_validate(row)

    row = conn.execute(
        """insert into price_series (name, series_type, unit, source, frequency, crop_id, region_id, description)
           values (%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        (name, series_type.value, unit.value, source, frequency, crop_id, region_id, description),
    ).fetchone()
    conn.commit()
    return PriceSeriesRead.model_validate(row)


def insert_observation(
    conn: psycopg.Connection,
    series_id: UUID,
    obs_date: date,
    value: Decimal,
    unit: Unit,
    source_url: Optional[str] = None,
    confidence: ConfidenceLevel = ConfidenceLevel.CONFIRMED,
    is_seed: bool = False,
) -> Optional[PriceObservationRead]:
    """Insert one raw observation. Returns None (not an error) if that
    (series_id, obs_date) already exists — re-running a worker over a date
    range it already covered is always safe and idempotent."""
    row = conn.execute(
        """insert into price_observations (series_id, obs_date, value, unit, source_url, confidence, is_seed)
           values (%s,%s,%s,%s,%s,%s,%s)
           on conflict (series_id, obs_date) do nothing
           returning *""",
        (series_id, obs_date, value, unit.value, source_url, confidence.value, is_seed),
    ).fetchone()
    conn.commit()
    return PriceObservationRead.model_validate(row) if row else None
