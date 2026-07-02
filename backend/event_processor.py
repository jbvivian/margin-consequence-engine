"""Shared event processing: one event, processed once, split per crop.

Guardrail 2.7 pipeline:
    source event -> event-driver impact (ONE row, unique per event+driver)
                 -> crop-specific impact vectors (one per crop, always both)
                 -> rotation-level consequence

Enforcement lives in three places at once:
  - DB: unique(event_id, driver_id) on event_driver_impacts — the same shared
    event physically cannot be processed twice for a driver.
  - DB: the no-fake-precision CHECK — a vector cannot carry a dollar figure
    without a conversion record (Guardrail 2.9).
  - Here: the split is rotation-first — BOTH crops always get a vector, even
    when one is explicitly neutral ("corn: margin neutral" in a soy trade
    shock is a finding, not an omission).

Direction semantics (documented, deterministic):
  `signal_direction` is the direction of the DRIVER's own metric (fertilizer
  price up, diesel up, rates up, basis strengthening up / widening down,
  output price up, production risk up). The stored vector direction is the
  MARGIN impact direction for that crop, derived from the driver category:
    input_cost / capital_cost : margin moves OPPOSITE the signal
    output_price / policy     : margin moves WITH the signal
    production_risk           : risk up -> margin pressure (down)

No LLM involvement anywhere (Guardrail 2.10) — magnitudes arrive as measured
numbers from the caller (v1: manual entry per SOURCE_REGISTRY.md), never
parsed out of headline text.
"""

import json
from decimal import Decimal
from typing import Optional, Sequence
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict

from backend import data_access as da
from backend.consequence_map import build_crop_consequence_map, build_rotation_consequence_map
from backend.countervailing import CountervailingCheck, evaluate_checks_for_driver
from backend.enums import ConfidenceLevel, Direction, DriverCategory, Unit, UrgencyStatus
from backend.materiality import UrgencyAssessment, assess_urgency
from backend.normalization import (
    NormalizationResult,
    directional_only,
    normalize_impact,
)
from backend.schemas import (
    ConsequenceMapRead,
    CropDriverImpactVectorRead,
    EventDriverImpactRead,
    SourceEventRead,
)


class AlreadyProcessedError(RuntimeError):
    """This event+driver already has an impact record (Guardrail 2.7)."""


class CropVectorSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_code: str
    vector: CropDriverImpactVectorRead
    normalization: NormalizationResult
    urgency: UrgencyAssessment


class ProcessedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: SourceEventRead
    impact: EventDriverImpactRead
    crop_summaries: list[CropVectorSummary]
    countervailing_checks: list[CountervailingCheck]
    consequence_maps: list[ConsequenceMapRead]  # P7-07: 2 per-crop + 1 rotation-level rollup


def _margin_direction(signal: Direction, category: DriverCategory) -> Direction:
    if signal is Direction.NEUTRAL:
        return Direction.NEUTRAL
    flip = {Direction.UP: Direction.DOWN, Direction.DOWN: Direction.UP}
    if category in (DriverCategory.INPUT_COST, DriverCategory.CAPITAL_COST):
        return flip[signal]                      # cost up -> margin down
    if category is DriverCategory.PRODUCTION_RISK:
        return flip[signal]                      # risk up -> margin pressure
    return signal                                # output_price / policy: with the signal


def process_event(
    event_id: UUID,
    magnitude: Optional[Decimal],
    magnitude_unit: Optional[Unit],
    signal_direction: Direction,
    reprocess_seed: bool = False,
    crop_scope: Optional[Sequence[str]] = None,
) -> ProcessedEvent:
    """Process one source event exactly once.

    magnitude/magnitude_unit are the measured size of the signal in the
    driver's native unit (e.g. +150 USD_PER_TON), or None when only the
    direction is known (pure directional pressure at entry).

    crop_scope: entry-time crop mapping (part of the manual event entry per
    SOURCE_REGISTRY.md). A driver may affect both crops in general while a
    specific event targets one — e.g. a soybean-specific tariff. Crops outside
    the scope get an explicit NEUTRAL vector ('Manual input' confidence: it
    records the analyst's entry-time mapping, not a structural fact). None
    means the driver's own affects_corn/affects_soy flags govern.

    reprocess_seed=True deletes any prior processing FOR SEED EVENTS ONLY —
    a test convenience so fixtures can rerun; real events can never be
    reprocessed through this path.
    """
    # H2/L11 input contract: magnitude is an UNSIGNED size; signal_direction is
    # the only sign carrier. A negative magnitude would double-negate downstream
    # (a price-down event raising a return). And magnitude/unit are all-or-nothing.
    if (magnitude is None) != (magnitude_unit is None):
        raise ValueError(
            "magnitude and magnitude_unit must be provided together or both omitted"
        )
    if magnitude is not None and magnitude < 0:
        raise ValueError(
            f"magnitude must be an unsigned size (got {magnitude}); "
            "use signal_direction to carry the sign"
        )

    with da.get_conn() as conn:
        event = da.fetch_event(conn, event_id)
        if event.driver_id is None:
            raise ValueError(
                "event has no driver mapping — v1 events must be driver-mapped at entry "
                "(SOURCE_REGISTRY.md, macro/event sources)"
            )
        driver = da.fetch_driver_by_id(conn, event.driver_id)
        metadata = da.fetch_driver_metadata(conn, driver.id)

        existing = conn.execute(
            "select id from event_driver_impacts where event_id=%s and driver_id=%s",
            (event.id, driver.id),
        ).fetchone()
        if existing:
            if reprocess_seed and event.is_seed:
                conn.execute(
                    "delete from event_driver_impacts where event_id=%s and driver_id=%s",
                    (event.id, driver.id),
                )  # crop vectors cascade (FK to event_driver_impacts)
                # consequence_maps does NOT cascade from event_driver_impacts —
                # its only FK is to source_events (crop_id=NULL rollup rows
                # have no single event_driver_impact to hang off). Delete
                # explicitly or a reprocess run orphans the prior run's maps
                # instead of replacing them (found by testing this reprocess
                # path for real: count went 3 -> 6 on a single re-run).
                conn.execute("delete from consequence_maps where event_id=%s", (event.id,))
            else:
                raise AlreadyProcessedError(
                    f"event {event.id} already processed for driver {driver.name!r} "
                    "(Guardrail 2.7: shared events are processed once)"
                )

        # --- the single event->driver impact record -------------------------
        is_directional = magnitude is None
        impact_row = conn.execute(
            """insert into event_driver_impacts
                 (event_id, driver_id, direction, magnitude, magnitude_unit,
                  is_directional_only, confidence)
               values (%s,%s,%s,%s,%s,%s,%s) returning *""",
            (
                event.id,
                driver.id,
                signal_direction.value,
                magnitude,
                magnitude_unit.value if magnitude_unit else None,
                is_directional,
                (ConfidenceLevel.DIRECTIONAL_ONLY if is_directional else event.confidence).value,
            ),
        ).fetchone()
        impact = EventDriverImpactRead.model_validate(impact_row)

        # --- split into crop vectors (always both crops) ---------------------
        region = da.fetch_region(conn, "Central Illinois", "high")
        crop_year = da.fetch_crop_year(conn, event.event_date.year)
        margin_dir = _margin_direction(signal_direction, driver.category)

        # A measured move in the driver's own price unit doubles as the
        # "confirmed price move" for the deterministic price gate (basis,
        # trade, ethanol gates are USD_PER_BUSHEL — TEST_SCENARIOS).
        confirmed_move = magnitude if magnitude_unit is Unit.USD_PER_BUSHEL else None
        confirmed_move_unit = magnitude_unit if confirmed_move is not None else None

        summaries: list[CropVectorSummary] = []
        for code, affects in (("CORN", driver.affects_corn), ("SOY", driver.affects_soy)):
            crop = da.fetch_crop(conn, code)
            in_scope = crop_scope is None or code in crop_scope
            # Data-driven critical-stage months for this crop (timing gate).
            critical_months = da.fetch_crop_critical_months(conn, crop.id, region.id, crop_year.id)

            if not affects or not in_scope:
                # Explicit neutral vector: "no impact" is a stated finding.
                if not affects:
                    reason = f"driver {driver.name!r} does not affect {code} — explicit neutral"
                    conf = ConfidenceLevel.HIGH          # structural fact
                else:
                    reason = (
                        f"event scope excludes {code} (entry-time mapping) — explicit neutral"
                    )
                    conf = ConfidenceLevel.MANUAL        # analyst's entry-time judgment
                norm = directional_only(reason)
                direction, is_dir_only = Direction.NEUTRAL, False
                usd, conv_id = None, None
                reason_note = norm.reason
            else:
                conversion = da.fetch_conversion(conn, driver.id, crop.id, region.id, crop_year.id)

                # LEDGER-FIRST exposure check, BEFORE normalization is even
                # attempted: which ledger line does this signal target, and
                # does this crop actually carry it? The target category comes
                # from this crop's conversion record if it has one, else from
                # any crop's conversion for the same driver+unit (the signal
                # is what it is — e.g. a USD_PER_TON anhydrous signal targets
                # 'nitrogen' no matter whose ledger we ask about).
                # A crop whose target line is $0 or absent has ZERO structural
                # exposure: the honest vector is explicit NEUTRAL — not a
                # dollar figure, and not vague directional pressure. This is
                # the corrected nitrogen_shock behavior TEST_SCENARIOS.md
                # documents (soybeans fix their own N).
                target_category: Optional[str] = (
                    conversion.ledger_line_category if conversion else None
                )
                if target_category is None and magnitude_unit is not None:
                    any_conv = conn.execute(
                        """select ledger_line_category from conversion_multipliers
                           where driver_id=%s and region_id=%s and crop_year_id=%s
                             and unit_from=%s and ledger_line_category is not null
                           limit 1""",
                        (driver.id, region.id, crop_year.id, magnitude_unit.value),
                    ).fetchone()
                    target_category = any_conv["ledger_line_category"] if any_conv else None

                if target_category is not None:
                    ledger = da.fetch_ledger(conn, crop.id, region.id, crop_year.id)
                    line_amt = conn.execute(
                        "select amount_per_acre from enterprise_ledger_lines "
                        "where ledger_id=%s and category=%s",
                        (ledger.id, target_category),
                    ).fetchone()
                    exposure = Decimal(line_amt["amount_per_acre"]) if line_amt else Decimal("0")
                    if exposure == 0:
                        norm = directional_only(
                            f"{code} carries {'a $0' if line_amt else 'no'} "
                            f"{target_category!r} ledger line — zero structural exposure, "
                            "vector is explicitly neutral"
                        )
                        summaries.append(
                            _persist_vector(
                                conn, event, impact, crop, driver, code,
                                Direction.NEUTRAL, None, None, False,
                                ConfidenceLevel.HIGH, norm, metadata, norm.reason,
                                critical_months=critical_months,
                            )
                        )
                        continue

                if magnitude is not None and magnitude_unit is not None:
                    norm = normalize_impact(magnitude, magnitude_unit, conversion, crop_year.id)
                else:
                    norm = directional_only("no measured magnitude supplied at entry")

                if norm.is_normalized:
                    direction, is_dir_only = margin_dir, False
                    conf = norm.confidence
                    usd, conv_id = norm.usd_per_acre, norm.conversion_multiplier_id
                else:
                    direction, is_dir_only = margin_dir, True
                    conf = ConfidenceLevel.DIRECTIONAL_ONLY
                    usd, conv_id = None, None
                reason_note = norm.reason

            summaries.append(
                _persist_vector(
                    conn, event, impact, crop, driver, code, direction,
                    usd, conv_id, is_dir_only, conf, norm, metadata, reason_note,
                    confirmed_move=confirmed_move,
                    confirmed_move_unit=confirmed_move_unit,
                    critical_months=critical_months,
                )
            )

        # --- countervailing checks (P7-06 upgrade): evaluate the narrow,
        # genuinely-checkable subset against real data; everything else stays
        # honestly unevaluated ---------------------------------------------
        moved_crop_code = crop_scope[0] if crop_scope and len(crop_scope) == 1 else None
        countervailing_checks = evaluate_checks_for_driver(
            conn, driver, metadata, region.id, crop_year.id,
            moved_crop_code=moved_crop_code,
            moved_direction=signal_direction if moved_crop_code else None,
            as_of=event.event_date,
        )

        # --- consequence maps (P7-07): one per crop + one rotation-level
        # rollup, all deterministic — no LLM anywhere (Guardrail 2.10) ------
        consequence_maps: list[ConsequenceMapRead] = []
        for s in summaries:
            create = build_crop_consequence_map(
                event, impact, driver, metadata, s.vector.crop_id, s.crop_code, s.vector,
                s.normalization, s.urgency, countervailing_checks,
            )
            consequence_maps.append(_insert_consequence_map(conn, create))

        corn_summary = next(s for s in summaries if s.crop_code == "CORN")
        soy_summary = next(s for s in summaries if s.crop_code == "SOY")
        rollup_create = build_rotation_consequence_map(
            event, driver, corn_summary.vector, soy_summary.vector,
            corn_summary.urgency, soy_summary.urgency,
        )
        consequence_maps.append(_insert_consequence_map(conn, rollup_create))

        conn.commit()
        return ProcessedEvent(
            event=event,
            impact=impact,
            crop_summaries=summaries,
            countervailing_checks=countervailing_checks,
            consequence_maps=consequence_maps,
        )


def _insert_consequence_map(conn: psycopg.Connection, create) -> ConsequenceMapRead:
    """create: ConsequenceMapCreate — typed loosely to avoid a circular
    import (consequence_map.py doesn't import from event_processor.py)."""
    row = conn.execute(
        """insert into consequence_maps
             (event_id, crop_id, consequence_type, direction, severity, time_horizon,
              confidence, structured_output, evidence, assumptions,
              alternative_explanations, recommended_action)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        (
            create.event_id, create.crop_id, create.consequence_type.value,
            create.direction, create.severity, create.time_horizon,
            create.confidence.value,
            json.dumps(create.structured_output),
            json.dumps(create.evidence) if create.evidence is not None else None,
            json.dumps(create.assumptions) if create.assumptions is not None else None,
            json.dumps(create.alternative_explanations) if create.alternative_explanations is not None else None,
            create.recommended_action,
        ),
    ).fetchone()
    return ConsequenceMapRead.model_validate(row)


def _persist_vector(
    conn: psycopg.Connection,
    event,
    impact,
    crop,
    driver,
    crop_code: str,
    direction: Direction,
    usd: Optional[Decimal],
    conv_id: Optional[UUID],
    is_dir_only: bool,
    conf: ConfidenceLevel,
    norm: NormalizationResult,
    metadata,
    reason_note: str,
    confirmed_move: Optional[Decimal] = None,
    confirmed_move_unit: Optional[Unit] = None,
    critical_months: frozenset[int] = frozenset(),
) -> CropVectorSummary:
    row = conn.execute(
        """insert into crop_driver_impact_vectors
             (event_id, event_driver_impact_id, crop_id, driver_id, direction,
              normalized_impact, normalized_unit, is_directional_only,
              conversion_multiplier_id, confidence)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        (
            event.id, impact.id, crop.id, driver.id, direction.value,
            usd, Unit.USD_PER_ACRE.value, is_dir_only, conv_id, conf.value,
        ),
    ).fetchone()
    vector = CropDriverImpactVectorRead.model_validate(row)
    urgency = (
        UrgencyAssessment(status=UrgencyStatus.LOW, reasons=(reason_note,))
        if direction is Direction.NEUTRAL
        else assess_urgency(
            norm,
            metadata,
            event.event_date,
            crop_code,
            critical_months=critical_months,
            confirmed_price_move=confirmed_move,
            confirmed_price_move_unit=confirmed_move_unit,
        )
    )
    return CropVectorSummary(
        crop_code=crop_code, vector=vector, normalization=norm, urgency=urgency
    )
