-- 06_snapshot_schema.sql
-- Phase 1 — Database Foundation
-- Deterministic output snapshots the UI reads from (Guardrail 8). The frontend
-- never recomputes these; it displays the latest accepted state.
--
-- Field lists mirror ARCHITECTURE_GUARDRAILS.md §4 "Required comparison metrics".

-- ---------------------------------------------------------------------------
-- crop_margin_snapshots  (per-crop margin state)
-- ---------------------------------------------------------------------------
create table crop_margin_snapshots (
    id                        uuid primary key default gen_random_uuid(),
    crop_id                   uuid not null references crops (id) on delete restrict,
    region_id                 uuid not null references regions (id) on delete restrict,
    crop_year_id              uuid not null references crop_years (id) on delete restrict,
    rotation_id               uuid references rotation_systems (id) on delete set null,
    snapshot_date             date not null,
    expected_yield            numeric,          -- BUSHELS_PER_ACRE
    smoothed_price            numeric,          -- USD_PER_BUSHEL (from price_derived_metrics)
    expected_revenue_per_acre numeric,          -- yield * smoothed price
    operating_cost_per_acre   numeric,
    operating_capital_base    numeric,
    total_cost_per_acre       numeric,
    expected_return_per_acre  numeric,          -- revenue - TOTAL cost (headline)
    margin_buffer             numeric,          -- revenue - OPERATING cost (cushion)
    pivot_distance            numeric,          -- signed $/bu to reach rotation crossover
    return_on_operating_capital numeric,        -- expected return / operating capital base
    urgency_status            text,             -- deterministic (Guardrail 2.10)
    confidence                text not null default 'Seeded',
    calculated_at             timestamptz not null default now(),
    unique (crop_id, region_id, crop_year_id, snapshot_date)
);

comment on table crop_margin_snapshots is 'Per-crop margin state incl. margin buffer, pivot distance, ROI. Written by the engine; read-only for the UI (Guardrail 8). pivot_distance depends on the OTHER crop and is finalized at the rotation level.';

-- ---------------------------------------------------------------------------
-- rotation_margin_snapshots  (rotation-level state)
-- ---------------------------------------------------------------------------
create table rotation_margin_snapshots (
    id                            uuid primary key default gen_random_uuid(),
    rotation_id                   uuid not null references rotation_systems (id) on delete cascade,
    crop_year_id                  uuid not null references crop_years (id) on delete restrict,
    snapshot_date                 date not null,
    corn_return_per_acre          numeric,
    soy_return_per_acre           numeric,
    raw_return_spread             numeric,      -- corn return - soy return
    corn_roi                      numeric,
    soy_roi                       numeric,
    roi_spread                    numeric,      -- corn ROI - soy ROI
    rotation_materiality_delta    numeric,
    rotation_posture              text,         -- 'corn_favored','soy_favored','neutral','mixed'
    risk_adjusted_rotation_posture text,
    soy_corn_price_ratio          numeric,      -- subordinate reference only
    ratio_divergence_flag         boolean,      -- diagnostic: ratio signal disagrees with cost-aware posture
    summary_status                text,
    calculated_at                 timestamptz not null default now(),
    unique (rotation_id, crop_year_id, snapshot_date)
);

comment on table rotation_margin_snapshots is 'Rotation-level state incl. posture, raw + ROI spread, and the SUBORDINATE soy:corn price ratio with divergence flag (never co-equal with return/ROI posture — ARCHITECTURE_GUARDRAILS.md Ledger Math).';

create index idx_crop_snapshots_lookup on crop_margin_snapshots (crop_id, crop_year_id, snapshot_date);
create index idx_rotation_snapshots_lookup on rotation_margin_snapshots (rotation_id, crop_year_id, snapshot_date);
