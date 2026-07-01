-- 05_event_schema.sql
-- Phase 1 — Database Foundation
-- Source events and the "process once, then split per crop" pipeline
-- (Guardrail 2.7): source_event -> event_driver_impact -> crop-specific impact
-- vectors -> consequence map.

-- ---------------------------------------------------------------------------
-- source_events  (one observed external occurrence, processed once)
-- ---------------------------------------------------------------------------
create table source_events (
    id          uuid primary key default gen_random_uuid(),
    event_type  text not null,                 -- 'fertilizer_shock','trade_shock','weather',...
    headline    text not null,
    description text,
    source_url  text,
    event_date  date not null,
    driver_id   uuid references drivers (id) on delete restrict,  -- v1: mapped at manual entry time
    confidence  text not null default 'Manual input',
    is_seed     boolean not null default false,
    created_at  timestamptz not null default now()
);

comment on table source_events is 'A single observed external occurrence (price move, headline, report). Processed once, then split per crop (Guardrail 2.7). v1 events are hand-entered with a driver mapping at entry time (SOURCE_REGISTRY.md).';

-- ---------------------------------------------------------------------------
-- event_driver_impacts  (event -> driver mapping; the single processing step)
-- ---------------------------------------------------------------------------
create table event_driver_impacts (
    id            uuid primary key default gen_random_uuid(),
    event_id      uuid not null references source_events (id) on delete cascade,
    driver_id     uuid not null references drivers (id) on delete restrict,
    direction     text not null,               -- 'up','down','neutral'
    magnitude     numeric,                      -- native-unit magnitude, if defensibly measured
    magnitude_unit text,
    is_directional_only boolean not null default false,
    confidence    text not null,
    created_at    timestamptz not null default now(),
    unique (event_id, driver_id),              -- one event is processed once per driver
    check (direction in ('up', 'down', 'neutral'))
);

comment on table event_driver_impacts is 'Maps a source event to a driver ONCE (Guardrail 2.7). The unique(event_id, driver_id) constraint prevents duplicate processing of the same shared event.';

-- ---------------------------------------------------------------------------
-- crop_driver_impact_vectors  (the per-crop split from one shared event)
-- ---------------------------------------------------------------------------
create table crop_driver_impact_vectors (
    id                     uuid primary key default gen_random_uuid(),
    event_id               uuid not null references source_events (id) on delete cascade,
    event_driver_impact_id uuid not null references event_driver_impacts (id) on delete cascade,
    crop_id                uuid not null references crops (id) on delete restrict,
    driver_id              uuid not null references drivers (id) on delete restrict,
    direction              text not null,       -- 'up','down','neutral'
    normalized_impact      numeric,             -- USD/acre, only when a valid conversion exists
    normalized_unit        text default 'USD_PER_ACRE',
    is_directional_only    boolean not null default false,
    conversion_multiplier_id uuid references conversion_multipliers (id) on delete set null,  -- audit path
    confidence             text not null,
    created_at             timestamptz not null default now(),
    unique (event_id, crop_id, driver_id),
    check (direction in ('up', 'down', 'neutral')),
    -- no fake precision: a dollar impact requires a conversion record (Guardrail 2.9)
    check (normalized_impact is null or conversion_multiplier_id is not null)
);

comment on table crop_driver_impact_vectors is 'One shared event split into per-crop impact vectors (Guardrail 2.7). A normalized_impact ($/acre) may only exist when backed by a conversion_multiplier_id; otherwise the vector is directional-only (Guardrail 2.9).';

-- ---------------------------------------------------------------------------
-- consequence_maps  (structured, classified interpretation object)
-- ---------------------------------------------------------------------------
create table consequence_maps (
    id                      uuid primary key default gen_random_uuid(),
    event_id                uuid not null references source_events (id) on delete cascade,
    crop_id                 uuid references crops (id) on delete set null,   -- null = rotation-level
    consequence_type        text not null,      -- 'margin_pressure','yield_risk','rotation_incentive',...
    direction               text,
    severity                text,
    time_horizon            text,
    confidence              text not null,
    structured_output       jsonb not null,     -- full structured consequence object
    evidence                jsonb,
    assumptions             jsonb,
    alternative_explanations jsonb,
    recommended_action      text,
    generated_at            timestamptz not null default now()
);

comment on table consequence_maps is 'Structured, classified output for one event (affected entity, direction, severity, horizon, confidence, evidence, assumptions, alternatives, recommended review). Produced deterministically before any narrative (Guardrail 2.10).';

create index idx_event_driver_impacts_event on event_driver_impacts (event_id);
create index idx_crop_vectors_event on crop_driver_impact_vectors (event_id);
create index idx_crop_vectors_crop on crop_driver_impact_vectors (crop_id);
create index idx_consequence_maps_event on consequence_maps (event_id);
