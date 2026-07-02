"""P6-03/P6-04: derived metrics — 7-day average and 14-day EMA.

Implements the storage half of Guardrail 2.5's smoothing waterfall (VWAP ->
14-day EMA -> 7-day average -> raw, flagged). VWAP is out of scope here per
SOURCE_REGISTRY.md's own note: true volume-weighted pricing isn't reliably
available from free public sources for regional cash grain — a known, accepted
gap, not a bug.

Derived metrics are stored SEPARATELY from raw observations and are fully
recalculable (Guardrail 2.4) — this module always recomputes the entire
series from the raw history and upserts, never mutates a raw observation, and
never reads price_derived_metrics as an input to itself.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple, Optional

import psycopg

from backend.enums import ConfidenceLevel, MetricType
from backend.schemas import PriceObservationRead

CENTS = Decimal("0.01")
EMA_PERIOD = 14
EMA_ALPHA = Decimal(2) / Decimal(EMA_PERIOD + 1)


class RawPoint(NamedTuple):
    obs_date: date
    value: Decimal


def _fetch_series_history(conn: psycopg.Connection, series_id) -> list[RawPoint]:
    rows = conn.execute(
        "select * from price_observations where series_id = %s order by obs_date",
        (series_id,),
    ).fetchall()
    observations = [PriceObservationRead.model_validate(r) for r in rows]
    return [RawPoint(o.obs_date, o.value) for o in observations]


def compute_avg_7d(points: list[RawPoint]) -> dict[date, Decimal]:
    """Trailing 7-calendar-day mean, computed at every date a raw observation
    exists. A series with sparse (e.g. weekly) cadence legitimately averages
    over whatever observations fall in the window — including just one; that
    is the correct answer for that cadence, not a special case to work around.
    """
    result: dict[date, Decimal] = {}
    for i, point in enumerate(points):
        window_start = point.obs_date - timedelta(days=6)
        window = [p.value for p in points[: i + 1] if p.obs_date >= window_start]
        avg = sum(window) / Decimal(len(window))
        result[point.obs_date] = avg.quantize(CENTS, rounding=ROUND_HALF_UP)
    return result


def compute_ema_14d(points: list[RawPoint]) -> dict[date, Decimal]:
    """Standard EMA, alpha = 2/(N+1), seeded with the first observation.
    Recomputed over the full ordered history every call (Guardrail 2.4:
    recalculable, not incrementally maintained)."""
    result: dict[date, Decimal] = {}
    ema: Decimal | None = None
    for point in points:
        ema = point.value if ema is None else (EMA_ALPHA * point.value + (1 - EMA_ALPHA) * ema)
        result[point.obs_date] = ema.quantize(CENTS, rounding=ROUND_HALF_UP)
    return result


def recompute_series(conn: psycopg.Connection, series_id) -> tuple[int, int]:
    """Recompute and upsert avg_7d + ema_14d for every date in this series'
    raw history. Returns (avg_7d_count, ema_14d_count)."""
    points = _fetch_series_history(conn, series_id)
    if not points:
        return 0, 0

    avg_7d = compute_avg_7d(points)
    ema_14d = compute_ema_14d(points)

    def upsert(metric_date: date, metric_type: MetricType, value: Decimal, method: str) -> None:
        conn.execute(
            """insert into price_derived_metrics
                 (series_id, metric_date, metric_type, value, method, confidence)
               values (%s,%s,%s,%s,%s,%s)
               on conflict (series_id, metric_date, metric_type)
               do update set value = excluded.value, method = excluded.method,
                             confidence = excluded.confidence, calculated_at = now()""",
            (series_id, metric_date, metric_type.value, value, method, ConfidenceLevel.NORMALIZED_ESTIMATE.value),
        )

    for d, v in avg_7d.items():
        upsert(d, MetricType.AVG_7D, v, "trailing 7-calendar-day mean of raw observations")
    for d, v in ema_14d.items():
        upsert(d, MetricType.EMA_14D, v, f"EMA alpha=2/{EMA_PERIOD + 1}, seeded at first observation")
    conn.commit()

    return len(avg_7d), len(ema_14d)


class SmoothedPrice(NamedTuple):
    value: Decimal
    tier: str  # 'vwap' | 'ema_14d' | 'avg_7d' — which waterfall rung answered
    confidence: ConfidenceLevel
    reason: str


def get_smoothed_price(
    conn: psycopg.Connection, series_name: str, as_of_date: date
) -> Optional[SmoothedPrice]:
    """The Guardrail 2.5 smoothing waterfall: VWAP -> 14-day EMA -> 7-day
    average, for the latest metric_date <= as_of_date. VWAP is never reached
    in v1 (SOURCE_REGISTRY.md's documented gap: no free source provides real
    volume data for regional cash grain) — kept in the order for when a VWAP
    metric type is ever populated, so the waterfall doesn't need rewriting.

    Returns None if the series has no price_series row or no derived metrics
    yet (e.g. before its ingestion worker has ever run) — the caller must
    fall back honestly, per Guardrail 2.9, rather than invent a number.
    """
    series = conn.execute("select id from price_series where name = %s", (series_name,)).fetchone()
    if series is None:
        return None

    for metric_type, tier in ((MetricType.VWAP, "vwap"), (MetricType.EMA_14D, "ema_14d"), (MetricType.AVG_7D, "avg_7d")):
        row = conn.execute(
            """select * from price_derived_metrics
               where series_id = %s and metric_type = %s and metric_date <= %s
               order by metric_date desc limit 1""",
            (series["id"], metric_type.value, as_of_date),
        ).fetchone()
        if row is not None:
            return SmoothedPrice(
                value=Decimal(str(row["value"])),
                tier=tier,
                confidence=ConfidenceLevel.NORMALIZED_ESTIMATE,
                reason=f"{tier} as of {row['metric_date']} (series {series_name!r})",
            )
    return None


def recompute_all_series(conn: psycopg.Connection) -> dict[str, tuple[int, int]]:
    """Recompute derived metrics for every price_series with at least one
    raw observation. Returns {series_name: (avg_7d_count, ema_14d_count)}."""
    series_rows = conn.execute(
        """select distinct ps.id, ps.name from price_series ps
           join price_observations po on po.series_id = ps.id"""
    ).fetchall()
    results = {}
    for row in series_rows:
        results[row["name"]] = recompute_series(conn, row["id"])
    return results


if __name__ == "__main__":
    from backend import data_access as da

    with da.get_conn() as conn:
        results = recompute_all_series(conn)
    for name, (n_avg, n_ema) in results.items():
        print(f"{name}: avg_7d={n_avg} ema_14d={n_ema}")
