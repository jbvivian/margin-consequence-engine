-- 14_narrative_explanations.sql
-- Phase 8 — Narrative & RAG Layer
-- Storage for LLM-generated explanations of consequence maps.
--
-- The structural guarantee (Guardrail 2.10/2.11) lives in this table's shape:
-- narrative text is stored in a SEPARATE table from the deterministic
-- consequence map, and this table has no columns for urgency, materiality,
-- severity, direction, or any dollar figure — there is physically nowhere for
-- generated text to land that the engine, snapshots, or gates ever read from.
-- The deterministic record stays the single source of truth; a narrative row
-- is commentary hanging off it.
--
-- ON DELETE CASCADE from consequence_maps is deliberate: event reprocessing
-- (event_processor.py) and test cleanup (conftest.clean_processing) delete
-- consequence_maps directly — the narrative explaining a deleted map is stale
-- by definition and must go with it. (Contrast the hard-won gotcha where
-- consequence_maps itself does NOT cascade from event_driver_impacts; this
-- table needs no such special handling because its one FK covers it.)

create table narrative_explanations (
    id                  uuid primary key default gen_random_uuid(),
    consequence_map_id  uuid not null references consequence_maps (id) on delete cascade,

    -- The five narrative outputs Guardrail 2.11 names — plain English only.
    explanation         text not null,      -- what happened, in structured-facts terms
    why_it_matters      text not null,
    what_could_offset_it text not null,     -- from countervailing checks
    what_to_watch_next  text not null,      -- from confirmation metrics / checks
    confidence_caveats  text not null,      -- directional-only, staleness, proxy caveats

    -- Provenance & staleness detection.
    model_id            text not null,      -- e.g. 'claude-sonnet-5'
    prompt_version      text not null,      -- template version that produced this
    input_hash          text not null,      -- sha256 of the canonical NarrativeInput JSON;
                                            -- if the map's current inputs hash differently,
                                            -- this narrative is stale and must be regenerated,
                                            -- never edited
    generated_at        timestamptz not null default now(),

    -- One current narrative per consequence map. Regeneration replaces
    -- (delete + insert), it never accumulates competing explanations.
    unique (consequence_map_id)
);

comment on table narrative_explanations is 'LLM-generated plain-English narration of one consequence map (Guardrail 2.11: the LLM explains only). Deliberately contains NO deterministic fields — urgency/severity/direction/dollars live solely on consequence_maps, which nothing in the RAG layer can write to.';

create index idx_narrative_explanations_map on narrative_explanations (consequence_map_id);

-- Same RLS posture as every other table (migration 10): anon may read the
-- narrative (the UI shows it on the Signal Card), never write it.
alter table narrative_explanations enable row level security;
drop policy if exists anon_read_narrative_explanations on narrative_explanations;
create policy anon_read_narrative_explanations
    on narrative_explanations for select to anon using (true);
