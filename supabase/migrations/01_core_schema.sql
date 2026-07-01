-- 01_core_schema.sql
-- Phase 1 — Database Foundation
-- Core entities: regions, crops, crop years, rotation systems + allocation,
-- and the configurable rotation thresholds table.
--
-- Maps to DATA_DICTIONARY.md "Core entities" and the schema-to-entity map.
-- rotation_thresholds lives HERE (core), not in the ledger migration — it is
-- rotation-scoped, e.g. the tunable soy:corn ratio_pivot_reference. Nothing in
-- the engine may hardcode these values (ARCHITECTURE_GUARDRAILS.md §Ledger Math,
-- "Soy:Corn Price Ratio").

-- ---------------------------------------------------------------------------
-- regions
-- ---------------------------------------------------------------------------
create table regions (
    id                uuid primary key default gen_random_uuid(),
    name              text not null,
    state             text not null,
    productivity_tier text not null,          -- e.g. 'high', 'medium', 'low'
    description       text,
    created_at        timestamptz not null default now(),
    unique (name, state, productivity_tier)
);

comment on table regions is 'A geography the engine models. MVP scope: central Illinois, high-productivity tier only.';

-- ---------------------------------------------------------------------------
-- crops
-- ---------------------------------------------------------------------------
create table crops (
    id         uuid primary key default gen_random_uuid(),
    name       text not null unique,          -- 'Corn', 'Soybeans'
    code       text not null unique,          -- 'CORN', 'SOY'
    created_at timestamptz not null default now()
);

comment on table crops is 'Corn or soybeans. MVP scope: exactly these two.';

-- ---------------------------------------------------------------------------
-- crop_years
-- ---------------------------------------------------------------------------
create table crop_years (
    id         uuid primary key default gen_random_uuid(),
    year       integer not null unique,
    start_date date,
    end_date   date,
    created_at timestamptz not null default now(),
    check (end_date is null or start_date is null or end_date >= start_date)
);

comment on table crop_years is 'A single growing/marketing year (e.g., 2026).';

-- ---------------------------------------------------------------------------
-- rotation_systems
-- ---------------------------------------------------------------------------
create table rotation_systems (
    id          uuid primary key default gen_random_uuid(),
    region_id   uuid not null references regions (id) on delete restrict,
    name        text not null,
    description text,
    created_at  timestamptz not null default now(),
    unique (region_id, name)
);

comment on table rotation_systems is 'A defined crop allocation for a region (MVP: 50/50 corn/soybean, central Illinois).';

-- ---------------------------------------------------------------------------
-- rotation_crop_members  (rotation <-> crop allocation weights)
-- ---------------------------------------------------------------------------
create table rotation_crop_members (
    id          uuid primary key default gen_random_uuid(),
    rotation_id uuid not null references rotation_systems (id) on delete cascade,
    crop_id     uuid not null references crops (id) on delete restrict,
    weight      numeric(5, 4) not null,        -- allocation share, 0..1
    created_at  timestamptz not null default now(),
    unique (rotation_id, crop_id),
    check (weight >= 0 and weight <= 1)
);

comment on table rotation_crop_members is 'Crop allocation weights within a rotation (e.g., corn 0.50, soy 0.50).';

-- ---------------------------------------------------------------------------
-- rotation_thresholds  (tunable posture/pivot references, never hardcoded)
-- ---------------------------------------------------------------------------
create table rotation_thresholds (
    id             uuid primary key default gen_random_uuid(),
    rotation_id    uuid not null references rotation_systems (id) on delete cascade,
    crop_year_id   uuid references crop_years (id) on delete restrict,
    threshold_type text not null,              -- e.g. 'ratio_pivot_reference'
    value          numeric not null,
    source         text not null,
    confidence     text not null,
    created_at     timestamptz not null default now(),
    unique (rotation_id, crop_year_id, threshold_type)
);

comment on table rotation_thresholds is 'Configurable posture/pivot thresholds (e.g., ratio_pivot_reference ~2.5) with source, crop year, confidence. Read at runtime; never hardcoded in the engine.';

create index idx_rotation_systems_region on rotation_systems (region_id);
create index idx_rotation_crop_members_rotation on rotation_crop_members (rotation_id);
create index idx_rotation_thresholds_rotation on rotation_thresholds (rotation_id);
