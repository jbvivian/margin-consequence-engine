-- 04_time_series_schema.sql
-- Phase 1 — Database Foundation
-- Raw observations vs. derived metrics — kept in SEPARATE tables per
-- Guardrails 2.3/2.4. Raw observations are immutable (append-only, enforced by
-- trigger). Derived metrics (7-day avg, 14-day EMA, VWAP, spot shock, basis)
-- are recalculable and may be updated/replaced when formulas change.

-- ---------------------------------------------------------------------------
-- price_series  (named raw time series)
-- ---------------------------------------------------------------------------
create table price_series (
    id          uuid primary key default gen_random_uuid(),
    name        text not null unique,          -- 'IL_central_corn_cash_bid','CBOT_ZC_settle','EIA_no2_diesel',...
    series_type text not null,                 -- 'cash_bid','futures','diesel','fertilizer','interest_rate','weather','river','basis'
    unit        text not null,                 -- USD_PER_BUSHEL, USD_PER_GALLON, USD_PER_TON, ...
    source      text not null,
    frequency   text,                          -- 'daily','weekly',...
    crop_id     uuid references crops (id) on delete set null,
    region_id   uuid references regions (id) on delete set null,
    description text,
    created_at  timestamptz not null default now()
);

comment on table price_series is 'A named raw time series (a price/observation stream). Metadata only; values live in price_observations.';

-- ---------------------------------------------------------------------------
-- price_observations  (RAW, IMMUTABLE — Guardrail 2.3)
-- ---------------------------------------------------------------------------
create table price_observations (
    id         uuid primary key default gen_random_uuid(),
    series_id  uuid not null references price_series (id) on delete restrict,
    obs_date   date not null,
    value      numeric not null,
    unit       text not null,
    source_url text,
    confidence text not null default 'Confirmed observation',
    is_seed    boolean not null default false,
    created_at timestamptz not null default now(),
    unique (series_id, obs_date)
);

comment on table price_observations is 'Raw, immutable observations exactly as observed. Never overwritten by smoothed/normalized/LLM values (Guardrail 2.3). Enforced append-only by trigger below.';

-- Append-only enforcement: block UPDATE and DELETE on raw observations.
create or replace function prevent_mutation_price_observations()
returns trigger
language plpgsql
as $$
begin
    raise exception 'price_observations is append-only (Guardrail 2.3): % is not permitted', tg_op;
end;
$$;

create trigger trg_price_observations_no_update
    before update on price_observations
    for each row execute function prevent_mutation_price_observations();

create trigger trg_price_observations_no_delete
    before delete on price_observations
    for each row execute function prevent_mutation_price_observations();

-- ---------------------------------------------------------------------------
-- price_derived_metrics  (RECALCULABLE — Guardrail 2.4)
-- ---------------------------------------------------------------------------
create table price_derived_metrics (
    id            uuid primary key default gen_random_uuid(),
    series_id     uuid not null references price_series (id) on delete cascade,
    metric_date   date not null,
    metric_type   text not null,               -- 'avg_7d','ema_14d','vwap','spot_shock','basis'
    value         numeric not null,
    method        text,                        -- how it was computed (smoothing tier used)
    inputs        jsonb,                        -- optional trace of inputs used
    confidence    text not null default 'Normalized estimate',
    calculated_at timestamptz not null default now(),
    unique (series_id, metric_date, metric_type)
);

comment on table price_derived_metrics is 'Derived/smoothed metrics stored separately from raw observations and recalculable when formulas/thresholds change (Guardrail 2.4). Smoothing waterfall: VWAP -> 14d EMA -> 7d avg -> raw(flagged).';

create index idx_price_observations_series_date on price_observations (series_id, obs_date);
create index idx_price_derived_series_date on price_derived_metrics (series_id, metric_date);
