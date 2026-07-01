-- 03_driver_schema.sql
-- Phase 1 — Database Foundation
-- Drivers (categories of external signal), their timing/materiality metadata,
-- and the single conversion_multipliers table that governs the Rule of the
-- Conversion Table (ARCHITECTURE_GUARDRAILS.md §2.8).
--
-- This migration also retro-attaches the FK constraints from
-- enterprise_ledger_lines to drivers and conversion_multipliers (declared in
-- 02_ledger_schema.sql).

-- ---------------------------------------------------------------------------
-- drivers
-- ---------------------------------------------------------------------------
create table drivers (
    id           uuid primary key default gen_random_uuid(),
    name         text not null unique,         -- 'fertilizer','fuel/diesel','basis',...
    category     text not null,                -- 'input_cost','capital_cost','output_price','production_risk',...
    affects_corn boolean not null default true,
    affects_soy  boolean not null default true,
    description  text,
    created_at   timestamptz not null default now()
);

comment on table drivers is 'A category of external signal that can move a ledger line (fertilizer, fuel, weather, trade policy, etc.).';

-- ---------------------------------------------------------------------------
-- driver_metadata  (timing, lag, decision windows, materiality thresholds)
-- ---------------------------------------------------------------------------
create table driver_metadata (
    id                          uuid primary key default gen_random_uuid(),
    driver_id                   uuid not null references drivers (id) on delete cascade,
    affected_ledger_lines       text[],         -- categories in enterprise_ledger_lines this driver moves
    signal_frequency            text,           -- 'daily','weekly','event',...
    impact_realization_lag_days integer,        -- lag before the impact is realized
    decision_window             text,           -- narrative window (e.g. 'pre-plant N purchase')
    timing_relevance            text,
    elasticity_before_lockin    text,           -- how much room to react before input lock-in
    elasticity_after_lockin     text,
    confirmation_metrics        jsonb,          -- what would confirm this signal
    countervailing_checks       jsonb,          -- offsetting indicators to check (Guardrail 7)
    normalization_method        text,           -- how it converts to $/acre, if defensible
    materiality_threshold       numeric,        -- deterministic urgency gate value...
    materiality_threshold_unit  text,           -- ...and its unit (USD_PER_ACRE, USD_PER_BUSHEL,...)
    default_materiality         text,           -- default assumption when no threshold applies
    source_confidence_required  text,
    created_at                  timestamptz not null default now(),
    unique (driver_id)
);

comment on table driver_metadata is 'Per-driver timing, lag, decision windows, confirmation/countervailing checks, and the deterministic materiality/urgency thresholds. materiality_threshold is read by materiality.py — the TEST_SCENARIOS gates are seeded here, never hardcoded.';

-- ---------------------------------------------------------------------------
-- conversion_multipliers  (Rule of the Conversion Table — single table)
-- ---------------------------------------------------------------------------
create table conversion_multipliers (
    id                   uuid primary key default gen_random_uuid(),
    driver_id            uuid references drivers (id) on delete restrict,
    crop_id              uuid references crops (id) on delete restrict,
    region_id            uuid references regions (id) on delete restrict,
    ledger_line_category text,                  -- target ledger line (e.g. 'nitrogen')
    unit_from            text not null,         -- source unit (e.g. USD_PER_TON)
    unit_to              text not null,         -- target unit (typically USD_PER_ACRE)
    multiplier           numeric,               -- linear factor, when applicable
    method               text,                  -- 'linear' | 'formula' | ...
    formula              text,                  -- explicit expression for non-linear conversions
    application_rate     numeric,               -- usage assumption (e.g. lb N per acre)
    application_rate_unit text,
    source               text not null,
    crop_year_id         uuid references crop_years (id) on delete restrict,
    confidence           text not null,
    created_at           timestamptz not null default now(),
    -- must carry a way to convert: either a linear multiplier or an explicit formula
    check (multiplier is not null or formula is not null)
);

comment on table conversion_multipliers is 'The single conversion table (Rule of the Conversion Table, Guardrail 2.8). Every raw signal in a native unit must pass through a record here to become USD/acre. Carries method/formula for non-linear cases. Missing/stale/low-confidence/inapplicable => engine defaults to Directional Pressure Only.';

-- ---------------------------------------------------------------------------
-- Retro-attach FK constraints declared in 02_ledger_schema.sql
-- ---------------------------------------------------------------------------
alter table enterprise_ledger_lines
    add constraint fk_ledger_lines_driver
    foreign key (driver_id) references drivers (id) on delete set null;

alter table enterprise_ledger_lines
    add constraint fk_ledger_lines_conversion
    foreign key (conversion_multiplier_id) references conversion_multipliers (id) on delete set null;

create index idx_driver_metadata_driver on driver_metadata (driver_id);
create index idx_conversion_driver on conversion_multipliers (driver_id);
create index idx_conversion_lookup on conversion_multipliers (driver_id, crop_id, region_id, crop_year_id);
