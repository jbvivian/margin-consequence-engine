"""P8-03..07: generate and store the Signal Card explanation.

Flow for one consequence map:

    assemble_input()   read the persisted map + its event/driver context
                       into a frozen NarrativeInput (no LLM yet)
    generate_narrative()  ONE API call; response validated against
                       NarrativeOutput (extra="forbid") — a response that
                       tries to emit an urgency/severity/dollar field fails
                       validation and is never stored
    store_narrative()  write ONLY to narrative_explanations (migration 14).
                       This module contains no INSERT/UPDATE against any
                       other table — the deterministic tables are not
                       reachable from the narrative layer.

Regeneration replaces (delete + insert under the unique(consequence_map_id)
constraint); narratives are never edited in place. The stored input_hash
records exactly which structured facts the prose explains — if the map is
ever reprocessed, its narratives are cascade-deleted with it (FK), and a
freshly assembled input hashing differently is the signal to regenerate.
"""

import json
from typing import Optional
from uuid import UUID

import anthropic
import psycopg
from pydantic import ValidationError

from backend import data_access as da
from backend.config import settings
from backend.rag.contract import (
    CountervailingCheckInput,
    CropImpactDetail,
    DeterministicClassification,
    EventContext,
    NarrativeInput,
    NarrativeOutput,
    RotationRollupDetail,
    TimingContext,
    input_hash,
)
from backend.rag.prompt_template import PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from backend.schemas import ConsequenceMapRead, NarrativeExplanationRead

# Kept explicit (not "latest") so the audit trail's model_id is meaningful
# and a model change is a deliberate, visible decision.
DEFAULT_MODEL = "claude-opus-4-8"
# Narratives are five short prose fields — a deliberately short output.
MAX_TOKENS = 2048


class NarrativeGenerationError(RuntimeError):
    """The model declined or returned output that failed the contract."""


def fetch_consequence_map(conn: psycopg.Connection, consequence_map_id: UUID) -> ConsequenceMapRead:
    row = conn.execute(
        "select * from consequence_maps where id = %s", (consequence_map_id,)
    ).fetchone()
    if row is None:
        raise LookupError(f"no consequence map {consequence_map_id}")
    return ConsequenceMapRead.model_validate(row)


def assemble_input(conn: psycopg.Connection, consequence_map_id: UUID) -> NarrativeInput:
    """Build the frozen LLM input from what the deterministic pipeline
    persisted — nothing is recomputed here, only restructured."""
    cmap = fetch_consequence_map(conn, consequence_map_id)
    event = da.fetch_event(conn, cmap.event_id)
    if event.driver_id is None:  # pragma: no cover — processed events always have one
        raise ValueError(f"event {event.id} has no driver mapping")
    driver = da.fetch_driver_by_id(conn, event.driver_id)
    metadata = da.fetch_driver_metadata(conn, driver.id)

    so = cmap.structured_output

    crop_detail: Optional[CropImpactDetail] = None
    rotation_detail: Optional[RotationRollupDetail] = None
    if cmap.crop_id is not None:
        impact = so["impact"]
        crop_detail = CropImpactDetail(
            crop=so["crop"],
            signal_direction=impact["signal_direction"],
            magnitude=impact["magnitude"],
            magnitude_unit=impact["magnitude_unit"],
            margin_direction=impact["margin_direction"],
            normalized_impact_usd_per_acre=impact["normalized_impact_usd_per_acre"],
            is_directional_only=impact["is_directional_only"],
            normalization_reason=so["normalization_reason"],
            urgency_reasons=[str(r) for r in so["urgency"]["reasons"]],
        )
    else:
        rotation_detail = RotationRollupDetail(
            rotation_effect=so["rotation_effect"],
            corn_direction=so["corn"]["direction"],
            corn_urgency=so["corn"]["urgency"],
            soy_direction=so["soy"]["direction"],
            soy_urgency=so["soy"]["urgency"],
        )

    checks_raw = (cmap.alternative_explanations or {}).get("countervailing_checks", [])
    metrics_raw = (cmap.evidence or {}).get("confirmation_metrics", []) or []
    conv_id = (cmap.assumptions or {}).get("conversion_multiplier_id")

    return NarrativeInput(
        consequence_map_id=str(cmap.id),
        event=EventContext(
            headline=event.headline,
            description=event.description,
            source_url=event.source_url,
            event_date=event.event_date.isoformat(),
            event_type=event.event_type,
            confidence=event.confidence.value,
        ),
        driver_name=driver.name,
        driver_category=driver.category.value,
        classification=DeterministicClassification(
            consequence_type=cmap.consequence_type.value,
            direction=cmap.direction,
            severity=cmap.severity,
            time_horizon=cmap.time_horizon,
            confidence=cmap.confidence.value,
            recommended_action=cmap.recommended_action,
        ),
        crop_detail=crop_detail,
        rotation_detail=rotation_detail,
        timing=TimingContext(
            impact_realization_lag_days=metadata.impact_realization_lag_days if metadata else None,
            decision_window=metadata.decision_window if metadata else None,
            timing_relevance=metadata.timing_relevance if metadata else None,
        ),
        countervailing_checks=[
            CountervailingCheckInput(
                description=str(c["description"]),
                state=str(c["state"]),
                evidence=c.get("evidence"),
            )
            for c in checks_raw
        ],
        confirmation_metrics=[
            m if isinstance(m, str) else json.dumps(m) for m in metrics_raw
        ],
        conversion_multiplier_id=str(conv_id) if conv_id else None,
    )


def generate_narrative(
    narrative_input: NarrativeInput,
    client: Optional[anthropic.Anthropic] = None,
    model: str = DEFAULT_MODEL,
) -> NarrativeOutput:
    """One API call, response validated against NarrativeOutput. The typed
    SDK errors (RateLimitError, APIStatusError, ...) propagate — callers
    decide retry policy; this layer never silently substitutes text."""
    if client is None:
        if not settings.anthropic_api_key:
            raise NarrativeGenerationError(
                "ANTHROPIC_API_KEY is not set in .env — required for Phase 8 narrative generation"
            )
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_message(narrative_input)}],
            output_format=NarrativeOutput,
        )
    except ValidationError as e:
        # messages.parse() validates the response text INSIDE the call
        # (TypeAdapter.validate_json), so a truncated response (MAX_TOKENS
        # hit), a plain-text decline, or an extra field raises here — before a
        # response object ever comes back. Convert to this layer's own error
        # instead of letting a raw pydantic error escape; truncation is the
        # usual cause, so name it in the message.
        raise NarrativeGenerationError(
            f"model output did not conform to NarrativeOutput for consequence map "
            f"{narrative_input.consequence_map_id} ({e.error_count()} validation error(s)) — "
            f"most often the response was truncated at MAX_TOKENS ({MAX_TOKENS})"
        ) from e

    if response.stop_reason == "refusal":
        raise NarrativeGenerationError(
            f"model declined to narrate consequence map {narrative_input.consequence_map_id}"
        )
    if response.parsed_output is None:
        # Reached only when the model returned no text block to validate (e.g.
        # an empty-content stop) — parse() had nothing to raise on above.
        raise NarrativeGenerationError(
            f"model returned no narratable content for consequence map "
            f"{narrative_input.consequence_map_id} (stop_reason={response.stop_reason})"
        )
    return response.parsed_output


def store_narrative(
    conn: psycopg.Connection,
    consequence_map_id: UUID,
    output: NarrativeOutput,
    generated_from_hash: str,
    model_id: str,
    prompt_version: str = PROMPT_VERSION,
) -> NarrativeExplanationRead:
    """The ONLY write in the narrative layer, and it targets ONLY
    narrative_explanations. Replace-not-edit: any prior narrative for this
    map is deleted first (unique constraint makes accumulation impossible
    anyway)."""
    conn.execute(
        "delete from narrative_explanations where consequence_map_id = %s",
        (consequence_map_id,),
    )
    row = conn.execute(
        """insert into narrative_explanations
             (consequence_map_id, explanation, why_it_matters, what_could_offset_it,
              what_to_watch_next, confidence_caveats, model_id, prompt_version, input_hash)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        (
            consequence_map_id,
            output.explanation,
            output.why_it_matters,
            output.what_could_offset_it,
            output.what_to_watch_next,
            output.confidence_caveats,
            model_id,
            prompt_version,
            generated_from_hash,
        ),
    ).fetchone()
    return NarrativeExplanationRead.model_validate(row)


def narrate_consequence_map(
    consequence_map_id: UUID,
    client: Optional[anthropic.Anthropic] = None,
    model: str = DEFAULT_MODEL,
) -> NarrativeExplanationRead:
    """End-to-end for one map: assemble -> generate -> store."""
    with da.get_conn() as conn:
        narrative_input = assemble_input(conn, consequence_map_id)
        output = generate_narrative(narrative_input, client=client, model=model)
        record = store_narrative(
            conn, consequence_map_id, output,
            generated_from_hash=input_hash(narrative_input), model_id=model,
        )
        conn.commit()
        return record


def narrate_event(
    event_id: UUID,
    client: Optional[anthropic.Anthropic] = None,
    model: str = DEFAULT_MODEL,
) -> list[NarrativeExplanationRead]:
    """Narrate all consequence maps for one processed event (2 per-crop +
    1 rotation rollup).

    Three phases so the batch is atomic without pinning a DB transaction open
    across slow LLM calls: assemble every input on ONE connection (the event,
    driver, and metadata are shared across the maps, so this is also where the
    per-map connection churn is avoided), release it during the network calls,
    then write all narratives in one short transaction — a failure on any map
    leaves none of this event's narratives written.
    """
    with da.get_conn() as conn:
        map_ids = [
            r["id"]
            for r in conn.execute(
                "select id from consequence_maps where event_id = %s order by crop_id nulls last",
                (event_id,),
            ).fetchall()
        ]
        if not map_ids:
            raise LookupError(f"event {event_id} has no consequence maps — process it first")
        inputs = [assemble_input(conn, mid) for mid in map_ids]

    outputs = [generate_narrative(ni, client=client, model=model) for ni in inputs]

    with da.get_conn() as conn:
        records = [
            store_narrative(
                conn, UUID(ni.consequence_map_id), out,
                generated_from_hash=input_hash(ni), model_id=model,
            )
            for ni, out in zip(inputs, outputs)
        ]
        conn.commit()
        return records


def is_stale(conn: psycopg.Connection, consequence_map_id: UUID) -> Optional[bool]:
    """Does the stored narrative still match the map's current inputs?
    None = no narrative exists yet. Freshness is decided by hash equality,
    never by judgment."""
    row = conn.execute(
        "select input_hash from narrative_explanations where consequence_map_id = %s",
        (consequence_map_id,),
    ).fetchone()
    if row is None:
        return None
    current = input_hash(assemble_input(conn, consequence_map_id))
    return row["input_hash"] != current
