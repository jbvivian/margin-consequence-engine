"""P9-02..09: generate and store the weekly brief.

Flow for one (rotation, crop year, week):

    assemble_brief_input()  read the persisted rotation/crop snapshots and the
                            week's consequence maps (+ their Phase 8 narratives)
                            into a frozen BriefInput. Nothing is recomputed —
                            only restructured. top_signals is ranked and the
                            overall confidence label is derived HERE, in Python:
                            which signals matter and how trustworthy the figures
                            are are engine judgments, not prose. (No LLM yet.)
    generate_brief_prose()  ONE API call; response validated against BriefOutput
                            (extra="forbid") — a response that tries to emit a
                            posture, dollar figure, urgency, or its own signal
                            list fails validation and is never stored.
    store_brief()           write the weekly_briefs row (deterministic
                            top_signals + confidence + LLM prose sections + the
                            provenance triple) AND the source_audit_trail rows,
                            in one transaction. This module writes to ONLY those
                            two tables — the deterministic tables are not
                            reachable from the brief layer.

Regeneration replaces (delete + insert under unique(rotation_id, week_start));
deleting the brief cascades its audit-trail rows (FK on delete cascade). The
stored input_hash records exactly which structured facts the prose explains — a
freshly assembled input hashing differently is the signal to regenerate.

Scope note (v1): the system models a single central-Illinois rotation, so a
week's consequence maps are all this rotation's. The crop/rotation SNAPSHOTS the
brief summarizes are rotation-scoped; the signal maps are filtered by week only.
If a second rotation is ever added, map selection must gain a rotation filter.
"""

import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

import anthropic
import psycopg
from pydantic import ValidationError

from backend import data_access as da
from backend.config import settings
from backend.enums import ConfidenceLevel
from backend.rag.brief_contract import (
    BriefInput,
    BriefOutput,
    CountervailingFacts,
    CropMarginFacts,
    RotationPostureFacts,
    SignalFacts,
    WatchItem,
    brief_input_hash,
)
from backend.rag.brief_prompt import BRIEF_PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from backend.schemas import WeeklyBriefRead

# Kept explicit (not "latest") so the brief's model_id is meaningful and a model
# change is a deliberate, visible decision — same discipline as Phase 8.
DEFAULT_MODEL = "claude-opus-4-8"
# Six prose sections — longer than a single narrative, still deliberately short.
MAX_TOKENS = 3072
# Keep the brief focused; the input's ordering already ranks by importance.
MAX_TOP_SIGNALS = 6

_URGENCY_RANK = {"High": 3, "Medium": 2, "Low": 1, "None": 0}

# Honesty ordering for the overall confidence label: the brief is only as
# trustworthy as its WEAKEST margin input, so the overall label is the
# most-caveated of the crop snapshots' confidences (lowest strength wins).
_CONF_STRENGTH = {
    ConfidenceLevel.HIGH: 8,
    ConfidenceLevel.CONFIRMED: 8,
    ConfidenceLevel.MEDIUM: 6,
    ConfidenceLevel.NORMALIZED_ESTIMATE: 5,
    ConfidenceLevel.PROXY: 4,
    ConfidenceLevel.MANUAL: 4,
    ConfidenceLevel.LOW: 3,
    ConfidenceLevel.DIRECTIONAL_ONLY: 2,
    ConfidenceLevel.SEEDED: 1,
}


class BriefGenerationError(RuntimeError):
    """The model declined or returned output that failed the contract."""


# ---------------------------------------------------------------------------
# Week helpers
# ---------------------------------------------------------------------------

def week_start_for(d: date) -> date:
    """Monday of the week containing d (ISO week start)."""
    return d - timedelta(days=d.weekday())


# ---------------------------------------------------------------------------
# Deterministic ranking / labeling (no LLM, no recomputation of engine figures)
# ---------------------------------------------------------------------------

def _rank_key(sf: SignalFacts):
    """Higher sorts first: urgency, then a directional-only penalty (a numeric
    impact outranks a directional-only signal at the same urgency), then the
    absolute $/acre size. Pure ordering off already-decided fields."""
    urgency = _URGENCY_RANK.get(sf.severity or "None", 0)
    directional_penalty = -1 if sf.is_directional_only else 0
    impact = (
        abs(Decimal(sf.normalized_impact_usd_per_acre))
        if sf.normalized_impact_usd_per_acre is not None
        else Decimal(0)
    )
    return (urgency, directional_penalty, impact)


def format_top_signals(signals: list[SignalFacts]) -> list[str]:
    """Render the ranked signals into short factual strings for the
    weekly_briefs.top_signals column. Deterministic templating — no prose, no
    figure the engine did not already produce (the frontend renders these
    verbatim)."""
    out: list[str] = []
    for s in signals:
        scope = s.crop if s.crop else "rotation"
        parts = [s.headline, f"{scope}: {s.consequence_type.replace('_', ' ')}"]
        if s.severity:
            parts.append(f"{s.severity} urgency")
        if s.normalized_impact_usd_per_acre is not None and not s.is_directional_only:
            tail = f"${s.normalized_impact_usd_per_acre}/acre"
            if s.direction:
                tail += f" margin {s.direction}"
            parts.append(tail)
        elif s.is_directional_only:
            parts.append("directional only")
        out.append(" — ".join(parts))
    return out


def _overall_confidence(confs: list[Optional[ConfidenceLevel]]) -> ConfidenceLevel:
    present = [c for c in confs if c is not None]
    if not present:
        return ConfidenceLevel.SEEDED
    return min(present, key=lambda c: _CONF_STRENGTH[c])


# ---------------------------------------------------------------------------
# Reads (this layer only reads deterministic tables — never writes them)
# ---------------------------------------------------------------------------

def _fetch_rotation_snapshot(conn, rotation_id: UUID, crop_year_id: UUID, week_end: date):
    return conn.execute(
        """select * from rotation_margin_snapshots
             where rotation_id=%s and crop_year_id=%s and snapshot_date <= %s
             order by snapshot_date desc limit 1""",
        (rotation_id, crop_year_id, week_end),
    ).fetchone()


def _fetch_crop_snapshot(conn, crop_id: UUID, crop_year_id: UUID, week_end: date):
    return conn.execute(
        """select * from crop_margin_snapshots
             where crop_id=%s and crop_year_id=%s and snapshot_date <= %s
             order by snapshot_date desc limit 1""",
        (crop_id, crop_year_id, week_end),
    ).fetchone()


def _fetch_week_signal_rows(conn, week_start: date, week_end: date):
    """Every consequence map generated in the brief week, with its event
    context, crop code, and Phase 8 narrative (if one exists)."""
    return conn.execute(
        """select cm.id as map_id, cm.crop_id, cm.consequence_type, cm.direction,
                  cm.severity, cm.confidence as map_confidence, cm.structured_output,
                  cm.evidence, cm.alternative_explanations, cm.recommended_action,
                  cm.event_id, se.headline, se.event_date, se.source_url,
                  se.confidence as event_confidence,
                  ne.explanation as narrative_explanation,
                  ne.why_it_matters as narrative_why_it_matters,
                  c.code as crop_code
             from consequence_maps cm
             join source_events se on se.id = cm.event_id
             left join narrative_explanations ne on ne.consequence_map_id = cm.id
             left join crops c on c.id = cm.crop_id
             where cm.generated_at::date between %s and %s
             order by cm.generated_at, cm.crop_id nulls last""",
        (week_start, week_end),
    ).fetchall()


def _str(v) -> Optional[str]:
    return None if v is None else str(v)


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def _crop_facts(row, code: str) -> Optional[CropMarginFacts]:
    if row is None:
        return None
    return CropMarginFacts(
        crop=code,
        snapshot_date=row["snapshot_date"].isoformat(),
        confidence=row["confidence"],
        expected_yield=_str(row["expected_yield"]),
        smoothed_price=_str(row["smoothed_price"]),
        expected_revenue_per_acre=_str(row["expected_revenue_per_acre"]),
        operating_cost_per_acre=_str(row["operating_cost_per_acre"]),
        expected_return_per_acre=_str(row["expected_return_per_acre"]),
        margin_buffer=_str(row["margin_buffer"]),
        return_on_operating_capital=_str(row["return_on_operating_capital"]),
        urgency_status=row["urgency_status"],
    )


def _signal_from_row(row) -> SignalFacts:
    so = row["structured_output"] or {}
    impact = so.get("impact") or {}
    event = so.get("event") or {}
    driver = so.get("driver") or {}
    return SignalFacts(
        consequence_map_id=str(row["map_id"]),
        crop=row["crop_code"],  # None for the rotation rollup
        headline=row["headline"],
        driver_name=driver.get("name", "unknown"),
        consequence_type=row["consequence_type"],
        direction=row["direction"],
        severity=row["severity"],
        confidence=row["map_confidence"],
        normalized_impact_usd_per_acre=impact.get("normalized_impact_usd_per_acre"),
        is_directional_only=bool(impact.get("is_directional_only", False)),
        recommended_action=row["recommended_action"],
        event_date=event.get("event_date") or row["event_date"].isoformat(),
        source_url=row["source_url"],
        narrative_explanation=row["narrative_explanation"],
        narrative_why_it_matters=row["narrative_why_it_matters"],
    )


def _collect_countervailing(rows) -> list[CountervailingFacts]:
    """One entry per distinct check across the week's signals (corn and soy
    maps of the same event share the same checks — dedup by description)."""
    seen: set[str] = set()
    out: list[CountervailingFacts] = []
    for row in rows:
        alt = row["alternative_explanations"] or {}
        for c in alt.get("countervailing_checks", []) or []:
            desc = str(c.get("description", ""))
            if desc in seen:
                continue
            seen.add(desc)
            evidence = c.get("evidence")
            out.append(
                CountervailingFacts(
                    signal_headline=row["headline"],
                    description=desc,
                    state=str(c.get("state", "unevaluated")),
                    evidence=None if evidence is None else str(evidence),
                )
            )
    return out


def _collect_watch_items(rows) -> list[WatchItem]:
    """Confirmation metrics to watch, one per distinct metric (dedup across the
    week's signals)."""
    seen: set[str] = set()
    out: list[WatchItem] = []
    for row in rows:
        evidence = row["evidence"] or {}
        for m in evidence.get("confirmation_metrics", []) or []:
            metric = m if isinstance(m, str) else json.dumps(m)
            if metric in seen:
                continue
            seen.add(metric)
            out.append(WatchItem(signal_headline=row["headline"], metric=metric))
    return out


def assemble_brief_input(
    conn: psycopg.Connection,
    rotation_id: UUID,
    crop_year_id: UUID,
    week_start: date,
) -> BriefInput:
    """Build the frozen brief input from what the deterministic pipeline
    persisted — restructured, never recomputed."""
    week_end = week_start + timedelta(days=6)

    year_row = conn.execute("select year from crop_years where id=%s", (crop_year_id,)).fetchone()
    if year_row is None:
        raise LookupError(f"crop year {crop_year_id} not found")

    rot = _fetch_rotation_snapshot(conn, rotation_id, crop_year_id, week_end)
    if rot is None:
        raise LookupError(
            f"no rotation snapshot for rotation {rotation_id}, crop year {crop_year_id} "
            f"on or before {week_end} — run the engine before generating a brief"
        )

    corn = da.fetch_crop(conn, "CORN")
    soy = da.fetch_crop(conn, "SOY")
    corn_snap = _fetch_crop_snapshot(conn, corn.id, crop_year_id, week_end)
    soy_snap = _fetch_crop_snapshot(conn, soy.id, crop_year_id, week_end)

    rows = _fetch_week_signal_rows(conn, week_start, week_end)
    signals = [_signal_from_row(r) for r in rows]
    signals.sort(key=_rank_key, reverse=True)
    top_signals = signals[:MAX_TOP_SIGNALS]

    corn_conf = ConfidenceLevel(corn_snap["confidence"]) if corn_snap else None
    soy_conf = ConfidenceLevel(soy_snap["confidence"]) if soy_snap else None

    return BriefInput(
        rotation_id=str(rotation_id),
        crop_year=year_row["year"],
        week_start=week_start.isoformat(),
        rotation_posture=RotationPostureFacts(
            snapshot_date=rot["snapshot_date"].isoformat(),
            rotation_posture=rot["rotation_posture"],
            risk_adjusted_rotation_posture=rot["risk_adjusted_rotation_posture"],
            raw_return_spread=_str(rot["raw_return_spread"]),
            roi_spread=_str(rot["roi_spread"]),
            margin_buffer_spread=_str(rot["margin_buffer_spread"]),
            soy_corn_price_ratio=_str(rot["soy_corn_price_ratio"]),
            ratio_divergence_flag=rot["ratio_divergence_flag"],
            summary_status=rot["summary_status"],
        ),
        corn=_crop_facts(corn_snap, "CORN"),
        soy=_crop_facts(soy_snap, "SOY"),
        top_signals=top_signals,
        countervailing=_collect_countervailing(rows),
        watch_items=_collect_watch_items(rows),
        confidence_label=_overall_confidence([corn_conf, soy_conf]).value,
    )


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def generate_brief_prose(
    brief_input: BriefInput,
    client: Optional[anthropic.Anthropic] = None,
    model: str = DEFAULT_MODEL,
) -> BriefOutput:
    """One API call, response validated against BriefOutput. Typed SDK errors
    propagate; this layer never silently substitutes text."""
    if client is None:
        if not settings.anthropic_api_key:
            raise BriefGenerationError(
                "ANTHROPIC_API_KEY is not set in .env — required for Phase 9 brief generation"
            )
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_message(brief_input)}],
            output_format=BriefOutput,
        )
    except ValidationError as e:
        # messages.parse() validates the response text INSIDE the call, so a
        # truncated response (MAX_TOKENS hit), a plain-text decline, or an extra
        # field raises here — before a response object comes back. Truncation is
        # the usual cause of a six-section brief overrunning, so name it.
        raise BriefGenerationError(
            f"model output did not conform to BriefOutput for the "
            f"{brief_input.week_start} brief ({e.error_count()} validation error(s)) — "
            f"most often the response was truncated at MAX_TOKENS ({MAX_TOKENS})"
        ) from e

    if response.stop_reason == "refusal":
        raise BriefGenerationError(
            f"model declined to write the {brief_input.week_start} brief"
        )
    if response.parsed_output is None:
        raise BriefGenerationError(
            f"model returned no brief content for {brief_input.week_start} "
            f"(stop_reason={response.stop_reason})"
        )
    return response.parsed_output


# ---------------------------------------------------------------------------
# Storage (the ONLY writes in this layer — weekly_briefs + source_audit_trail)
# ---------------------------------------------------------------------------

def _write_audit_trail(
    conn: psycopg.Connection,
    brief_id: UUID,
    brief_input: BriefInput,
    rows,
    corn_snap,
    soy_snap,
    rot_snap,
    model_id: str,
    prompt_version: str,
) -> None:
    """Provenance for the brief (Guardrail 9): which snapshots, events, and LLM
    call fed it, so the demo can distinguish deterministic vs real vs seeded vs
    LLM-generated. Snapshot-derived figures are logged as 'assumption' (the
    closest existing source type for a deterministic derived result) carrying
    the snapshot's own confidence label, so a seeded/normalized snapshot shows
    up honestly as such."""
    entries: list[tuple] = []

    # Deterministic snapshot inputs (carry the snapshot's confidence label).
    entries.append(
        ("assumption", None, rot_snap["id"], None,
         "rotation posture and spreads (rotation snapshot)", None)
    )
    if corn_snap is not None:
        entries.append(
            ("assumption", None, corn_snap["id"], None,
             "corn margin figures (crop snapshot)", corn_snap["confidence"])
        )
    if soy_snap is not None:
        entries.append(
            ("assumption", None, soy_snap["id"], None,
             "soybean margin figures (crop snapshot)", soy_snap["confidence"])
        )

    # Real external events behind the week's signals (dedup by event).
    seen_events: set = set()
    for row in rows:
        if row["event_id"] in seen_events:
            continue
        seen_events.add(row["event_id"])
        entries.append(
            ("event", row["event_id"], None, row["source_url"],
             f"signal: {row['headline']}", row["event_confidence"])
        )

    # The LLM prose itself.
    entries.append(
        ("llm_explanation", None, None, None,
         f"weekly brief prose ({model_id}, prompt {prompt_version})", None)
    )

    for source_type, event_id, snapshot_id, source_url, used_for, confidence in entries:
        conn.execute(
            """insert into source_audit_trail
                 (brief_id, event_id, snapshot_id, source_type, source_url, used_for, confidence)
               values (%s,%s,%s,%s,%s,%s,%s)""",
            (brief_id, event_id, snapshot_id, source_type, source_url, used_for, confidence),
        )


def store_brief(
    conn: psycopg.Connection,
    rotation_id: UUID,
    crop_year_id: UUID,
    week_start: date,
    brief_input: BriefInput,
    output: BriefOutput,
    rows,
    corn_snap,
    soy_snap,
    rot_snap,
    model_id: str,
    prompt_version: str = BRIEF_PROMPT_VERSION,
) -> WeeklyBriefRead:
    """The ONLY write path in the brief layer, targeting ONLY weekly_briefs and
    source_audit_trail. Replace-not-edit: any prior brief for this
    (rotation, week) is deleted first (its audit-trail rows cascade), then the
    row is rebuilt — briefs are never edited in place."""
    conn.execute(
        "delete from weekly_briefs where rotation_id=%s and week_start=%s",
        (rotation_id, week_start),
    )
    brief_row = conn.execute(
        """insert into weekly_briefs
             (rotation_id, crop_year_id, week_start, executive_summary, corn_section,
              soy_section, rotation_section, top_signals, countervailing_section,
              watch_next_section, confidence, model_id, prompt_version, input_hash)
           values (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s) returning *""",
        (
            rotation_id,
            crop_year_id,
            week_start,
            output.executive_summary,
            output.corn_section,
            output.soy_section,
            output.rotation_section,
            json.dumps(format_top_signals(brief_input.top_signals)),
            output.countervailing_section,
            output.watch_next_section,
            brief_input.confidence_label,
            model_id,
            prompt_version,
            brief_input_hash(brief_input),
        ),
    ).fetchone()
    brief = WeeklyBriefRead.model_validate(brief_row)

    _write_audit_trail(
        conn, brief.id, brief_input, rows, corn_snap, soy_snap, rot_snap,
        model_id=model_id, prompt_version=prompt_version,
    )
    return brief


# ---------------------------------------------------------------------------
# End-to-end
# ---------------------------------------------------------------------------

def generate_brief(
    rotation_id: UUID,
    crop_year_id: UUID,
    week_start: date,
    client: Optional[anthropic.Anthropic] = None,
    model: str = DEFAULT_MODEL,
) -> WeeklyBriefRead:
    """End-to-end for one (rotation, crop year, week): assemble -> generate ->
    store. The DB transaction is not held open across the slow LLM call — inputs
    are read on one connection, the network call happens with no transaction
    pinned, then the write happens in one short transaction."""
    week_end = week_start + timedelta(days=6)
    with da.get_conn() as conn:
        brief_input = assemble_brief_input(conn, rotation_id, crop_year_id, week_start)
        rows = _fetch_week_signal_rows(conn, week_start, week_end)
        corn = da.fetch_crop(conn, "CORN")
        soy = da.fetch_crop(conn, "SOY")
        corn_snap = _fetch_crop_snapshot(conn, corn.id, crop_year_id, week_end)
        soy_snap = _fetch_crop_snapshot(conn, soy.id, crop_year_id, week_end)
        rot_snap = _fetch_rotation_snapshot(conn, rotation_id, crop_year_id, week_end)

    output = generate_brief_prose(brief_input, client=client, model=model)

    with da.get_conn() as conn:
        brief = store_brief(
            conn, rotation_id, crop_year_id, week_start, brief_input, output,
            rows, corn_snap, soy_snap, rot_snap, model_id=model,
        )
        conn.commit()
        return brief


def is_brief_stale(conn: psycopg.Connection, brief_id: UUID) -> Optional[bool]:
    """Does the stored brief still match its current deterministic inputs?
    None = the brief carries no input_hash (e.g. never had prose generated).
    Freshness is decided by hash equality, never by judgment."""
    row = conn.execute(
        "select rotation_id, crop_year_id, week_start, input_hash from weekly_briefs where id=%s",
        (brief_id,),
    ).fetchone()
    if row is None:
        raise LookupError(f"no weekly brief {brief_id}")
    if row["input_hash"] is None:
        return None
    current = brief_input_hash(
        assemble_brief_input(conn, row["rotation_id"], row["crop_year_id"], row["week_start"])
    )
    return row["input_hash"] != current
