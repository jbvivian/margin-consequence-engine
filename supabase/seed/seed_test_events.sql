-- seed_test_events.sql  (P1-10)
-- Phase 1 — Database Foundation: the seven TEST_SCENARIOS.md source events.
--
-- Events only — no impacts. The deterministic engine (Phase 3) and shared
-- event processing (Phase 7) create event_driver_impacts and
-- crop_driver_impact_vectors FROM these; seeding those here would bypass the
-- exact logic the fixtures exist to test.
--
-- Per SOURCE_REGISTRY.md, v1 events are hand-entered and mapped to a driver at
-- entry time (driver_id set here). All rows flagged is_seed = true and
-- confidence 'Seeded demo data' so the UI can delineate them (Guardrail 9).
-- Re-runnable: delete-then-insert on seeded rows.

begin;

delete from source_events where is_seed = true;

insert into source_events (event_type, headline, description, source_url, event_date, driver_id, confidence, is_seed)
select v.etype, v.headline, v.descr, null, v.edate::date, d.id, 'Seeded demo data', true
from (values
  ('fertilizer_shock', 'Anhydrous ammonia jumps $200/ton on natural gas spike',
   'TEST_SCENARIOS nitrogen_shock: regional anhydrous price rises sharply during the spring pre-plant window (primary fixture magnitude $200/ton). Expected: corn margin down (high N demand), soy ~neutral (legume fixes own N), rotation tilts soy. Urgency High if normalized impact >$20/acre.',
   '2026-03-10', 'fertilizer'),
  ('fuel_shock', 'Diesel up $2.00/gal in two weeks on refinery outages',
   'TEST_SCENARIOS diesel_spike: farm diesel rises entering planting (primary fixture magnitude $2.00/gal). Expected: both crops margin down (corn slightly more via drying/tillage), rotation ~neutral. Urgency High if normalized impact >$10/acre.',
   '2026-04-15', 'fuel_diesel'),
  ('interest_rate', 'Strong jobs report pushes rate-cut expectations out; operating loan proxies firm',
   'TEST_SCENARIOS strong_jobs_report: capital cost pressure via operating loan rates. Expected: both crops margin down (corn more working-capital intensive), rotation ~neutral. Urgency Medium (lagged effect at renewal).',
   '2026-06-05', 'interest_working_capital'),
  ('logistics_disruption', 'Low Mississippi River stage halves barge drafts at St. Louis',
   'TEST_SCENARIOS river_disruption: barge capacity constrained in the export window. Expected: basis widens for both, soy hit harder (export share), corn slightly favored (domestic ethanol demand). Urgency High if basis move >$0.15/bu.',
   '2026-09-20', 'river_logistics'),
  ('trade_shock', 'Major buyer announces retaliatory tariff review on U.S. soybeans',
   'TEST_SCENARIOS soybean_trade_shock: export demand threat concentrated in soybeans. Expected: corn ~neutral, soy margin down hard, corn favored on rotation. Urgency High on confirmed immediate price impact; directional until confirmed.',
   '2026-05-12', 'trade_exports'),
  ('demand_shock', 'Weekly ethanol grind falls 8% as margins compress',
   'TEST_SCENARIOS ethanol_demand_weakness: corn-specific demand weakness. Expected: corn margin down hard, soy ~neutral, soy favored on rotation. Urgency High if implied corn price impact >$0.10/bu.',
   '2026-06-18', 'ethanol_biofuels'),
  ('weather_risk', 'Flash drought develops across central IL entering pollination',
   'TEST_SCENARIOS july_drought_risk: heat/dryness at corn pollination, ahead of soy pod fill. Expected: yield risk up for both (stage-dependent), rotation effect depends on timing/severity. Directional only — no defensible per-event yield conversion in v1. Urgency High during critical growth stages.',
   '2026-07-08', 'weather_yield')
) as v(etype, headline, descr, edate, dname)
join drivers d on d.name = v.dname;

commit;
