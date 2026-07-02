-- 12_structured_driver_timing.sql
-- Hardening (pre-Phase-5). Replaces prose/hardcoded urgency+timing logic with
-- structured data (review findings M2 + M6).
--
-- M2: urgency escalation for directional-only signals was decided by
-- substring-matching free text in default_materiality ('medium', 'critical
-- growth stage'). Reword the seed prose and urgency silently changes. Replace
-- with explicit structured columns.
--
-- M6: the corn/soy critical growth-stage calendar was a hardcoded dict in
-- materiality.py. Move it into data so stage assumptions change without a code
-- deploy — consistent with driver metadata carrying timing relevance.

-- Structured urgency inputs on driver_metadata ----------------------------
alter table driver_metadata
    add column is_production_risk boolean not null default false;

alter table driver_metadata
    add column default_urgency text
        check (default_urgency is null or default_urgency in ('High','Medium','Low','None'));

comment on column driver_metadata.is_production_risk is
'True = a yield/production-risk driver whose urgency is gated by crop critical-stage timing (see crop_critical_stages). Replaces substring-matching prose.';
comment on column driver_metadata.default_urgency is
'Deterministic fallback urgency for a directional-only signal from this driver when no dollar/price gate applies (e.g. interest-rate lagged effect = Medium). Read by materiality.py; never parsed from prose.';

-- Crop critical-stage calendar (per crop / region / crop year) ------------
create table crop_critical_stages (
    id           uuid primary key default gen_random_uuid(),
    crop_id      uuid not null references crops (id) on delete cascade,
    region_id    uuid not null references regions (id) on delete restrict,
    crop_year_id uuid not null references crop_years (id) on delete restrict,
    stage_name   text not null,
    month        integer not null check (month between 1 and 12),
    source       text not null,
    confidence   text not null,
    created_at   timestamptz not null default now(),
    unique (crop_id, region_id, crop_year_id, month)
);

comment on table crop_critical_stages is
'Months in which a crop is in a yield-critical growth stage (e.g. corn pollination ~July, soybean pod fill ~August). Data-driven timing for the materiality timing gate; supersedes the former hardcoded CRITICAL_STAGE_MONTHS constant.';

alter table crop_critical_stages enable row level security;
create policy anon_read_crop_critical_stages
    on crop_critical_stages for select to anon using (true);
