"""Countervailing signal checks (Guardrail §7).

Every negative pressure signal must ship with its offsetting checks — the
things that, if true, would weaken or reverse the read. Checks are seeded per
driver in driver_metadata.countervailing_checks; this module turns them into
structured, per-signal records for the consequence map and audit trail.

Phase 7 upgrade: now that Phase 6 ingestion exists, SOME checks are genuinely
evaluable — but only a narrow, explicit set was found to actually map to data
this system has. Reviewed all 14 seeded drivers' checks against what's
actually ingested (SOURCE_REGISTRY.md): most reference data this system does
not have and structurally never will from market APIs (a farm's own
prepayment status, contract terms, inventory levels) or data no ingestion
worker was ever built for (CME/CBOT futures, natural gas prices, river
stage, weather forecasts — all real per SOURCE_REGISTRY but out of the P6
scope). Exactly THREE checks are genuinely, deterministically evaluable with
what exists, and only those get upgraded — matched by exact check text tied
to a specific driver, never fuzzy/semantic matching (that would be exactly
the kind of narrative-layer judgment Guardrail 2.10 reserves for Phase 8).
Everything else stays honestly 'unevaluated' — that was always the correct
answer for them and remains so.
"""

from enum import Enum
from typing import Optional

import psycopg
from pydantic import BaseModel, ConfigDict

from backend.engine import OPERATING_CAPITAL_BASE_CATEGORIES
from backend.enums import Direction, LedgerLineCategory
from backend.schemas import DriverMetadataRead, DriverRead


class CheckState(str, Enum):
    UNEVALUATED = "unevaluated"   # no data source exists to check this
    SUPPORTS = "supports"         # check evaluated: offsets the signal
    REFUTES = "refutes"           # check evaluated: does not offset


class CountervailingCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str
    state: CheckState = CheckState.UNEVALUATED
    evidence: Optional[str] = None  # populated when a check is actually evaluated


def checks_for_driver(metadata: Optional[DriverMetadataRead]) -> list[CountervailingCheck]:
    """The seeded countervailing checks for a driver, as structured records,
    all unevaluated. Returns an empty list only when the driver has no seeded
    checks at all — that absence is itself a visible data-quality fact, never
    silently dropped."""
    if metadata is None or not metadata.countervailing_checks:
        return []
    return [
        CountervailingCheck(description=str(item))
        for item in metadata.countervailing_checks
    ]


def _evaluate_working_capital_intensity(
    conn: psycopg.Connection, region_id, crop_year_id
) -> Optional[CountervailingCheck]:
    """'corn vs soy working-capital intensity difference' (interest_working_capital).
    Structural — always evaluable from ledger data alone, no ingestion needed:
    corn's operating capital base is roughly double soy's (seeded farmdoc
    figures: ~$615 vs ~$309/acre), so a rate move hits corn harder in dollar
    terms even at an identical rate. Confirms the check every time it fires."""
    bases = {}
    for code in ("CORN", "SOY"):
        row = conn.execute(
            """select coalesce(sum(l.amount_per_acre), 0) as base
               from enterprise_ledger_lines l
               join enterprise_ledgers led on led.id = l.ledger_id
               join crops c on c.id = led.crop_id
               where c.code = %s and led.region_id = %s and led.crop_year_id = %s
                 and l.line_type = 'cost' and l.category = any(%s)""",
            (code, region_id, crop_year_id, [c.value for c in OPERATING_CAPITAL_BASE_CATEGORIES]),
        ).fetchone()
        bases[code] = row["base"] if row else None
    if bases["CORN"] is None or bases["SOY"] is None or bases["SOY"] == 0:
        return None
    ratio = bases["CORN"] / bases["SOY"]
    return CountervailingCheck(
        description="corn vs soy working-capital intensity difference",
        state=CheckState.SUPPORTS,
        evidence=(
            f"corn operating capital base ${bases['CORN']}/acre vs soy ${bases['SOY']}/acre "
            f"({ratio:.2f}x) — a rate move affects corn's dollar cost more, structurally"
        ),
    )


def _evaluate_soybean_nitrogen_resilience(
    conn: psycopg.Connection, region_id, crop_year_id
) -> Optional[CountervailingCheck]:
    """'soybean relative margin resilience' (fertilizer driver). Structural —
    soybeans are a legume and fix their own nitrogen, reflected in the seeded
    ledger as an explicit $0 nitrogen line. Always evaluable, no ingestion
    dependency."""
    row = conn.execute(
        """select l.amount_per_acre from enterprise_ledger_lines l
           join enterprise_ledgers led on led.id = l.ledger_id
           join crops c on c.id = led.crop_id
           where c.code = 'SOY' and led.region_id = %s and led.crop_year_id = %s
             and l.category = %s""",
        (region_id, crop_year_id, LedgerLineCategory.NITROGEN.value),
    ).fetchone()
    if row is None:
        return None
    return CountervailingCheck(
        description="soybean relative margin resilience",
        state=CheckState.SUPPORTS if row["amount_per_acre"] == 0 else CheckState.REFUTES,
        evidence=f"soy nitrogen ledger line is ${row['amount_per_acre']}/acre",
    )


def _evaluate_output_price_countermove(
    conn: psycopg.Connection, moved_crop_code: str, moved_direction: Direction, as_of
) -> Optional[CountervailingCheck]:
    """'counter-move in the other crop' (output_price driver). `moved_direction`
    is the EVENT's own signal direction for the crop the price move was
    reported on — already known by the caller (event_processor.py has it as
    impact.direction), not re-derived here. This function only determines the
    OTHER crop's own recent trend from its two most recent raw observations
    and compares. Data-dependent: needs at least 2 real observations for the
    other crop — stays unevaluated (returns None) until that exists."""
    if moved_direction is Direction.NEUTRAL:
        return None  # no clear signal direction to compare against

    other_code = "SOY" if moved_crop_code == "CORN" else "CORN"
    series_name = {"CORN": "central_il_corn_cash_bid", "SOY": "central_il_soybean_cash_bid"}[other_code]

    rows = conn.execute(
        """select obs_date, value from price_observations po
           join price_series ps on ps.id = po.series_id
           where ps.name = %s and obs_date <= %s
           order by obs_date desc limit 2""",
        (series_name, as_of),
    ).fetchall()
    if len(rows) < 2:
        return None  # not enough history yet for the other crop

    latest, prior = rows[0]["value"], rows[1]["value"]
    if latest == prior:
        return None  # flat — no trend to compare
    other_direction = Direction.UP if latest > prior else Direction.DOWN

    if other_direction != moved_direction:
        return CountervailingCheck(
            description="counter-move in the other crop",
            state=CheckState.SUPPORTS,
            evidence=(
                f"{other_code} moved {other_direction.value} ({prior} -> {latest} as of "
                f"{rows[0]['obs_date']}) while the signal moved {moved_direction.value} — a genuine counter-move"
            ),
        )
    return CountervailingCheck(
        description="counter-move in the other crop",
        state=CheckState.REFUTES,
        evidence=(
            f"{other_code} also moved {other_direction.value} ({prior} -> {latest} as of "
            f"{rows[0]['obs_date']}) — same direction, not a counter-move (looks like a broad market move)"
        ),
    )


def evaluate_checks_for_driver(
    conn: psycopg.Connection,
    driver: DriverRead,
    metadata: Optional[DriverMetadataRead],
    region_id,
    crop_year_id,
    moved_crop_code: Optional[str] = None,
    moved_direction: Optional[Direction] = None,
    as_of=None,
) -> list[CountervailingCheck]:
    """The seeded checks for this driver, with the narrow, genuinely-evaluable
    subset upgraded from unevaluated to a real supports/refutes verdict.
    Everything not explicitly matched below stays unevaluated — that is the
    honest answer for it, not a gap to eventually fill by guessing."""
    checks = checks_for_driver(metadata)
    evaluated_by_text: dict[str, CountervailingCheck] = {}

    if driver.name == "interest_working_capital":
        result = _evaluate_working_capital_intensity(conn, region_id, crop_year_id)
        if result:
            evaluated_by_text[result.description] = result
    elif driver.name == "fertilizer":
        result = _evaluate_soybean_nitrogen_resilience(conn, region_id, crop_year_id)
        if result:
            evaluated_by_text[result.description] = result
    elif driver.name == "output_price" and moved_crop_code and moved_direction and as_of:
        result = _evaluate_output_price_countermove(conn, moved_crop_code, moved_direction, as_of)
        if result:
            evaluated_by_text[result.description] = result

    return [evaluated_by_text.get(c.description, c) for c in checks]
