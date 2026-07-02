"""Snapshot writer: runs the deterministic engine and persists its output.

The only component that writes crop_margin_snapshots and
rotation_margin_snapshots. The UI reads these tables and NEVER computes
margin math itself (Guardrail 8); the LLM layer narrates them and never
alters them (Guardrail 2.11).

Snapshots are derived state: recalculable, upserted per (crop, region, year,
date) — unlike price_observations, which are raw and append-only.

Smoothed price source (Guardrail 2.5 waterfall, VWAP -> 14d EMA -> 7d avg):
tried first via derived_metrics.get_smoothed_price against each crop's cash-
bid series (populated once usda_ams_illinois_grain.py has run — Phase 6).
Falls back to the seeded expected_price ledger assumption when no derived
metric exists yet for that series, which is the honest v1 state before the
ingestion worker has run. Each crop snapshot's own `confidence` reflects
which source actually answered: 'Normalized estimate' when a real derived
metric was used, 'Seeded demo data' when it fell back to the assumption —
never a single blanket label papering over the difference.
"""

from datetime import date
from decimal import Decimal
from typing import Optional, Sequence
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from backend import data_access as da
from backend.derived_metrics import get_smoothed_price
from backend.engine import CropEconomics, RotationEconomics, compute_crop_economics, compute_rotation
from backend.enums import ConfidenceLevel, Direction, UrgencyStatus
from backend.schemas import CropMarginSnapshotRead, RotationMarginSnapshotRead

# Canonical cash-bid series names — must match what usda_ams_illinois_grain.py
# (Phase 6) writes into price_series, so the waterfall lookup here finds them
# the moment that worker has run.
CASH_BID_SERIES = {
    "CORN": "central_il_corn_cash_bid",
    "SOY": "central_il_soybean_cash_bid",
}

_URGENCY_RANK = {
    UrgencyStatus.NONE: 0,
    UrgencyStatus.LOW: 1,
    UrgencyStatus.MEDIUM: 2,
    UrgencyStatus.HIGH: 3,
}


class SnapshotRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corn_snapshot: CropMarginSnapshotRead
    soy_snapshot: CropMarginSnapshotRead
    rotation_snapshot: RotationMarginSnapshotRead
    rotation: RotationEconomics


def write_snapshots(
    snapshot_date: date,
    crop_year: int,
    apply_event_ids: Optional[Sequence[UUID]] = None,
    urgency_by_crop: Optional[dict[str, UrgencyStatus]] = None,
) -> SnapshotRun:
    """Compute both crops, finalize the rotation, persist all three snapshots.

    apply_event_ids: events whose stored crop impact vectors should adjust
    expected return (signed: margin-down vectors subtract). None/empty =
    baseline snapshot from the seeded ledgers alone.

    urgency_by_crop: deterministic urgency already assessed by
    event_processor for the applied events (the max across vectors is used).
    Baseline snapshots get UrgencyStatus.NONE.
    """
    apply_event_ids = list(apply_event_ids or [])
    urgency_by_crop = urgency_by_crop or {}

    with da.get_conn() as conn:
        region = da.fetch_region(conn, "Central Illinois", "high")
        cy = da.fetch_crop_year(conn, crop_year)
        rotation = da.fetch_rotation(conn, region.id)
        thresholds = da.fetch_rotation_thresholds(conn, rotation.id, cy.id)

        # N2: applied events must belong to this crop year, or their vectors
        # would silently not join and produce a baseline masquerading as a
        # shock snapshot. Fail loudly instead.
        if apply_event_ids:
            wrong = conn.execute(
                """select count(*) from source_events
                   where id = any(%s) and extract(year from event_date)::int <> %s""",
                (list(apply_event_ids), crop_year),
            ).fetchone()["count"]
            if wrong:
                raise ValueError(
                    f"{wrong} applied event(s) are not in crop year {crop_year} — "
                    "snapshot crop year and event year must agree"
                )

        required = (
            "ratio_pivot_reference",
            "posture_neutral_band_return_per_acre",
            "posture_neutral_band_roi",
        )
        missing = [t for t in required if t not in thresholds]
        if missing:
            raise LookupError(
                f"rotation_thresholds missing {missing} — thresholds are data, not code; "
                "seed them before running the engine"
            )

        econ: dict[str, CropEconomics] = {}
        meta: dict[str, dict] = {}
        price_confidence: dict[str, ConfidenceLevel] = {}
        for code in ("CORN", "SOY"):
            crop = da.fetch_crop(conn, code)
            ledger = da.fetch_ledger(conn, crop.id, region.id, cy.id)
            lines = da.fetch_ledger_lines(conn, ledger.id)
            assumptions = da.fetch_ledger_assumptions(conn, ledger.id)
            for needed in ("expected_yield", "expected_price"):
                if needed not in assumptions:
                    raise LookupError(f"{code} ledger missing {needed!r} assumption")

            smoothed = get_smoothed_price(conn, CASH_BID_SERIES[code], snapshot_date)
            if smoothed is not None:
                price = smoothed.value
                price_confidence[code] = smoothed.confidence
            else:
                price = assumptions["expected_price"].value
                price_confidence[code] = ConfidenceLevel.SEEDED

            adjustment = Decimal("0")
            if apply_event_ids:
                rows = conn.execute(
                    """select direction, normalized_impact from crop_driver_impact_vectors
                       where crop_id = %s and event_id = any(%s)
                         and normalized_impact is not null""",
                    (crop.id, apply_event_ids),
                ).fetchall()
                for r in rows:
                    signed = Decimal(r["normalized_impact"])
                    if r["direction"] == Direction.DOWN.value:
                        signed = -signed
                    adjustment += signed

            econ[code] = compute_crop_economics(
                crop_code=code,
                expected_yield=assumptions["expected_yield"].value,
                smoothed_price=price,
                ledger_lines=lines,
                impact_adjustment=adjustment,
            )
            meta[code] = {"crop_id": crop.id, "ledger": ledger}

        buffer_band = thresholds.get("posture_neutral_band_buffer")
        rot = compute_rotation(
            corn=econ["CORN"],
            soy=econ["SOY"],
            ratio_pivot_reference=thresholds["ratio_pivot_reference"].value,
            neutral_band_return=thresholds["posture_neutral_band_return_per_acre"].value,
            neutral_band_roi=thresholds["posture_neutral_band_roi"].value,
            neutral_band_buffer=buffer_band.value if buffer_band else None,
        )

        snaps: dict[str, CropMarginSnapshotRead] = {}
        for code, final in (("CORN", rot.corn), ("SOY", rot.soy)):
            urgency = urgency_by_crop.get(code, UrgencyStatus.NONE)
            confidence = price_confidence[code]
            row = conn.execute(
                """insert into crop_margin_snapshots
                     (crop_id, region_id, crop_year_id, rotation_id, snapshot_date,
                      expected_yield, smoothed_price, expected_revenue_per_acre,
                      operating_cost_per_acre, operating_capital_base, total_cost_per_acre,
                      expected_return_per_acre, margin_buffer, pivot_distance,
                      return_on_operating_capital, urgency_status, confidence)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   on conflict (crop_id, region_id, crop_year_id, snapshot_date)
                   do update set
                      rotation_id = excluded.rotation_id,
                      expected_yield = excluded.expected_yield,
                      smoothed_price = excluded.smoothed_price,
                      expected_revenue_per_acre = excluded.expected_revenue_per_acre,
                      operating_cost_per_acre = excluded.operating_cost_per_acre,
                      operating_capital_base = excluded.operating_capital_base,
                      total_cost_per_acre = excluded.total_cost_per_acre,
                      expected_return_per_acre = excluded.expected_return_per_acre,
                      margin_buffer = excluded.margin_buffer,
                      pivot_distance = excluded.pivot_distance,
                      return_on_operating_capital = excluded.return_on_operating_capital,
                      urgency_status = excluded.urgency_status,
                      confidence = excluded.confidence,
                      calculated_at = now()
                   returning *""",
                (
                    meta[code]["crop_id"], region.id, cy.id, rotation.id, snapshot_date,
                    final.expected_yield, final.smoothed_price, final.expected_revenue_per_acre,
                    final.operating_cost_per_acre, final.operating_capital_base,
                    final.total_cost_per_acre, final.expected_return_per_acre,
                    final.margin_buffer, final.pivot_distance,
                    final.return_on_operating_capital, urgency.value, confidence.value,
                ),
            ).fetchone()
            snaps[code] = CropMarginSnapshotRead.model_validate(row)

        rot_row = conn.execute(
            """insert into rotation_margin_snapshots
                 (rotation_id, crop_year_id, snapshot_date,
                  corn_return_per_acre, soy_return_per_acre, raw_return_spread,
                  corn_roi, soy_roi, roi_spread, margin_buffer_spread,
                  rotation_materiality_delta,
                  rotation_posture, risk_adjusted_rotation_posture,
                  soy_corn_price_ratio, ratio_divergence_flag, summary_status)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               on conflict (rotation_id, crop_year_id, snapshot_date)
               do update set
                  corn_return_per_acre = excluded.corn_return_per_acre,
                  soy_return_per_acre = excluded.soy_return_per_acre,
                  raw_return_spread = excluded.raw_return_spread,
                  corn_roi = excluded.corn_roi,
                  soy_roi = excluded.soy_roi,
                  roi_spread = excluded.roi_spread,
                  margin_buffer_spread = excluded.margin_buffer_spread,
                  rotation_materiality_delta = excluded.rotation_materiality_delta,
                  rotation_posture = excluded.rotation_posture,
                  risk_adjusted_rotation_posture = excluded.risk_adjusted_rotation_posture,
                  soy_corn_price_ratio = excluded.soy_corn_price_ratio,
                  ratio_divergence_flag = excluded.ratio_divergence_flag,
                  summary_status = excluded.summary_status,
                  calculated_at = now()
               returning *""",
            (
                rotation.id, cy.id, snapshot_date,
                rot.corn.expected_return_per_acre, rot.soy.expected_return_per_acre,
                rot.raw_return_spread, rot.corn.return_on_operating_capital,
                rot.soy.return_on_operating_capital, rot.roi_spread,
                rot.margin_buffer_spread,
                None,  # rotation_materiality_delta: reserved for an event-driven delta (M9)
                rot.rotation_posture.value,
                rot.risk_adjusted_rotation_posture, rot.soy_corn_price_ratio,
                rot.ratio_divergence_flag, "; ".join(rot.posture_reasons),
            ),
        ).fetchone()
        rotation_snapshot = RotationMarginSnapshotRead.model_validate(rot_row)

        conn.commit()
        return SnapshotRun(
            corn_snapshot=snaps["CORN"],
            soy_snapshot=snaps["SOY"],
            rotation_snapshot=rotation_snapshot,
            rotation=rot,
        )
