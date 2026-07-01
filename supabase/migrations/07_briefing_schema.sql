-- 07_briefing_schema.sql
-- Phase 1 — Database Foundation
-- Weekly briefs (generated from structured outputs, Phase 9) and the source
-- audit trail that backs every brief and derived result (Guardrail 9).

-- ---------------------------------------------------------------------------
-- weekly_briefs
-- ---------------------------------------------------------------------------
create table weekly_briefs (
    id                   uuid primary key default gen_random_uuid(),
    rotation_id          uuid references rotation_systems (id) on delete set null,
    crop_year_id         uuid references crop_years (id) on delete set null,
    week_start           date not null,
    executive_summary    text,
    corn_section         text,
    soy_section          text,
    rotation_section     text,
    top_signals          jsonb,
    countervailing_section text,
    watch_next_section   text,
    confidence           text not null default 'Seeded',
    generated_at         timestamptz not null default now(),
    unique (rotation_id, week_start)
);

comment on table weekly_briefs is 'Generated weekly margin summaries. Built from structured deterministic outputs, not raw articles (BUILD_SEQUENCE Phase 9). Explains rotation posture; source-backed and caveated.';

-- ---------------------------------------------------------------------------
-- source_audit_trail  (source references + logic trace)
-- ---------------------------------------------------------------------------
create table source_audit_trail (
    id          uuid primary key default gen_random_uuid(),
    brief_id    uuid references weekly_briefs (id) on delete cascade,
    event_id    uuid references source_events (id) on delete set null,
    snapshot_id uuid,                           -- crop or rotation snapshot id (polymorphic, not FK-constrained)
    source_type text not null,                  -- 'observation','conversion','driver','event','assumption','llm_explanation'
    source_url  text,
    used_for    text,                           -- what this source justified
    confidence  text,
    created_at  timestamptz not null default now()
);

comment on table source_audit_trail is 'Per-brief (and per-result) source references and logic trace. Lets the demo distinguish real vs seeded vs proxy vs LLM-generated vs deterministic (Guardrail 9).';

create index idx_audit_brief on source_audit_trail (brief_id);
create index idx_audit_event on source_audit_trail (event_id);
create index idx_weekly_briefs_lookup on weekly_briefs (rotation_id, week_start);
