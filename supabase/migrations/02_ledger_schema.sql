-- 02_ledger_schema.sql
-- Phase 1 — Database Foundation
-- Enterprise ledgers: the baseline economic model (revenue + cost line items)
-- for one crop, one region, one crop year. Without this the engine knows a
-- price changed but cannot say what it means per acre (DATA_DICTIONARY.md).
--
-- Forward-reference note: ledger lines connect back to a driver and to a
-- conversion record, but drivers/conversion_multipliers are created in
-- 03_driver_schema.sql. The driver_id / conversion_multiplier_id FK columns are
-- declared here as plain uuids and their FK constraints are added in migration
-- 03, once those tables exist. This preserves the BUILD_SEQUENCE.md ordering
-- (ledger before driver) without a circular dependency.

-- ---------------------------------------------------------------------------
-- enterprise_ledgers  (header)
-- ---------------------------------------------------------------------------
create table enterprise_ledgers (
    id           uuid primary key default gen_random_uuid(),
    crop_id      uuid not null references crops (id) on delete restrict,
    region_id    uuid not null references regions (id) on delete restrict,
    crop_year_id uuid not null references crop_years (id) on delete restrict,
    name         text,
    source       text,                         -- e.g. 'U of I farmdoc, central IL high-productivity'
    confidence   text not null default 'Seeded',
    created_at   timestamptz not null default now(),
    unique (crop_id, region_id, crop_year_id)
);

comment on table enterprise_ledgers is 'Baseline revenue/cost model for one crop, one region, one crop year.';

-- ---------------------------------------------------------------------------
-- enterprise_ledger_lines
-- ---------------------------------------------------------------------------
create table enterprise_ledger_lines (
    id                     uuid primary key default gen_random_uuid(),
    ledger_id              uuid not null references enterprise_ledgers (id) on delete cascade,
    line_type              text not null,       -- 'revenue' | 'cost'
    category               text not null,       -- 'nitrogen','seed','diesel','land','corn revenue',...
    cost_class             text,                -- 'operating' | 'ownership' | 'overhead' | 'land' | null for revenue
    unit                   text,                -- native unit of quantity (e.g. LB_PER_ACRE, USD_PER_ACRE)
    quantity               numeric,
    price                  numeric,
    amount_per_acre        numeric not null,    -- resolved USD/acre for this line
    driver_id              uuid,                -- FK added in 03_driver_schema.sql
    conversion_multiplier_id uuid,              -- FK added in 03_driver_schema.sql (audit path)
    notes                  text,
    created_at             timestamptz not null default now(),
    check (line_type in ('revenue', 'cost')),
    check (cost_class is null or cost_class in ('operating', 'ownership', 'overhead', 'land'))
);

comment on table enterprise_ledger_lines is 'A single revenue or cost line within a ledger. cost_class drives the operating/total/capital-base aggregations in ARCHITECTURE_GUARDRAILS.md Ledger Math.';
comment on column enterprise_ledger_lines.cost_class is 'operating | ownership | overhead | land. Determines inclusion in operating cost, total cost, and operating capital base.';

-- ---------------------------------------------------------------------------
-- ledger_assumptions  (yield/price/cost assumptions + sources)
-- ---------------------------------------------------------------------------
create table ledger_assumptions (
    id              uuid primary key default gen_random_uuid(),
    ledger_id       uuid not null references enterprise_ledgers (id) on delete cascade,
    assumption_type text not null,              -- 'expected_yield','expected_price','application_rate',...
    value           numeric not null,
    unit            text not null,              -- e.g. BUSHELS_PER_ACRE, USD_PER_BUSHEL
    source          text not null,
    confidence      text not null default 'Seeded',
    created_at      timestamptz not null default now()
);

comment on table ledger_assumptions is 'Yield/price/cost assumptions behind a ledger, each with a unit, source, and confidence.';

create index idx_ledger_lines_ledger on enterprise_ledger_lines (ledger_id);
create index idx_ledger_lines_driver on enterprise_ledger_lines (driver_id);
create index idx_ledger_assumptions_ledger on ledger_assumptions (ledger_id);
create index idx_enterprise_ledgers_lookup on enterprise_ledgers (crop_id, region_id, crop_year_id);
