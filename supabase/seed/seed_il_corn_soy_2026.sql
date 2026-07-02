-- seed_il_corn_soy_2026.sql  (P1-09)
-- Phase 1 — Database Foundation: baseline seed for central Illinois
-- high-productivity 50/50 corn/soybean rotation, crop year 2026.
--
-- PRIMARY SOURCE: University of Illinois farmdoc, "2026 Illinois Crop
-- Budgets", Table 2 (Central Illinois — High Productivity Farmland),
-- Schnitkey & Paulson. Original release Aug 2025, REVISED JANUARY 2026.
-- https://farmdoc.illinois.edu/assets/management/crop-budgets/crop_budgets_2026.pdf
-- Columns used: corn-after-soybeans and soybeans-after-corn (the 50/50 rotation).
--
-- Confidence labels follow ARCHITECTURE_GUARDRAILS.md §9. Fertilizer N/P/K
-- split of farmdoc's aggregate line is a Normalized estimate (documented below).
-- Re-runnable: parents use ON CONFLICT DO NOTHING; child rows are
-- delete-then-insert scoped to the seeded parents.

begin;

-- ---------------------------------------------------------------------------
-- Core: region, crops, crop year, rotation, weights, thresholds
-- ---------------------------------------------------------------------------
insert into regions (name, state, productivity_tier, description) values
  ('Central Illinois', 'IL', 'high',
   'Central Illinois high-productivity farmland per farmdoc budget regions (FBFM data).')
on conflict (name, state, productivity_tier) do nothing;

insert into crops (name, code) values
  ('Corn', 'CORN'),
  ('Soybeans', 'SOY')
on conflict (name) do nothing;

insert into crop_years (year, start_date, end_date) values
  (2026, '2026-01-01', '2026-12-31')
on conflict (year) do nothing;

insert into rotation_systems (region_id, name, description)
select r.id, '50/50 Corn-Soybean Rotation',
       'Half corn-after-soybeans, half soybeans-after-corn on central IL high-productivity farmland.'
from regions r
where r.name = 'Central Illinois' and r.productivity_tier = 'high'
on conflict (region_id, name) do nothing;

insert into rotation_crop_members (rotation_id, crop_id, weight)
select rs.id, c.id, 0.5
from rotation_systems rs
cross join crops c
where rs.name = '50/50 Corn-Soybean Rotation'
  and c.code in ('CORN', 'SOY')
on conflict (rotation_id, crop_id) do nothing;

insert into rotation_thresholds (rotation_id, crop_year_id, threshold_type, value, source, confidence)
select rs.id, cy.id, v.ttype, v.val, v.src, v.conf
from rotation_systems rs, crop_years cy,
     (values
       ('ratio_pivot_reference', 2.5,
        'Historic soy:corn price ratio benchmark (rule of thumb; see farmdoc rotation discussions). Subordinate reference only per ARCHITECTURE_GUARDRAILS.',
        'Medium confidence'),
       -- Posture neutral bands: |spread| within the band => neutral for that
       -- comparison metric. Engineering defaults, tunable without code changes
       -- (ARCHITECTURE_GUARDRAILS: no thresholds hardcoded in Python).
       ('posture_neutral_band_return_per_acre', 10.0,
        'Engineering default: raw return spreads within +/-$10/acre are treated as rotation-neutral. Tunable.',
        'Manual input'),
       ('posture_neutral_band_roi', 0.01,
        'Engineering default: ROI spreads within +/-1 percentage point are treated as rotation-neutral. Tunable.',
        'Manual input'),
       -- Buffer spreads are structurally larger than return spreads, so the
       -- risk-adjusted buffer signal gets its own band (not the return band).
       ('posture_neutral_band_buffer', 25.0,
        'Engineering default: margin-buffer spreads within +/-$25/acre are treated as rotation-neutral for the risk-adjusted buffer signal. Tunable.',
        'Manual input')
     ) as v(ttype, val, src, conf)
where rs.name = '50/50 Corn-Soybean Rotation' and cy.year = 2026
on conflict (rotation_id, crop_year_id, threshold_type) do nothing;

-- ---------------------------------------------------------------------------
-- Enterprise ledgers (headers)
-- ---------------------------------------------------------------------------
insert into enterprise_ledgers (crop_id, region_id, crop_year_id, name, source, confidence)
select c.id, r.id, cy.id,
       c.name || ' — Central IL High Productivity — 2026',
       'farmdoc 2026 Illinois Crop Budgets, Table 2, Central IL High Productivity (rev. Jan 2026)',
       'High confidence'
from crops c, regions r, crop_years cy
where c.code in ('CORN', 'SOY')
  and r.name = 'Central Illinois' and r.productivity_tier = 'high'
  and cy.year = 2026
on conflict (crop_id, region_id, crop_year_id) do nothing;

-- Re-runnability: clear child rows of the seeded ledgers before inserting.
delete from enterprise_ledger_lines where ledger_id in
  (select id from enterprise_ledgers where name like '%Central IL High Productivity — 2026');
delete from ledger_assumptions where ledger_id in
  (select id from enterprise_ledgers where name like '%Central IL High Productivity — 2026');

-- ---------------------------------------------------------------------------
-- Ledger lines — CORN (corn-after-soybeans, $/acre)
-- cost_class per ARCHITECTURE_GUARDRAILS Ledger Math:
--   operating = seed, fertilizer(N/P/K), chemicals, fuel, repairs, drying,
--               storage, crop insurance, hired labor, operating interest
--   ownership = machinery + building depreciation
--   overhead  = machine hire, utilities, light vehicle, bldg repair/rent,
--               farm insurance, misc
--   land      = cash rent
-- ---------------------------------------------------------------------------
insert into enterprise_ledger_lines
  (ledger_id, line_type, category, cost_class, unit, amount_per_acre, include_in_metrics, notes)
select l.id, v.line_type, v.category, v.cost_class, 'USD_PER_ACRE', v.amount, v.in_metrics, v.notes
from enterprise_ledgers l
join crops c on c.id = l.crop_id and c.code = 'CORN'
cross join (values
  -- revenue
  ('revenue', 'corn_revenue',        null,        1024.0, true,
   'farmdoc crop revenue = 241 bu x $4.25. Engine metric recomputes as yield x smoothed price.'),
  ('revenue', 'government_payments', null,          56.0, false,
   'ARC/PLC projected payment (farmdoc). EXCLUDED from Expected Revenue metric (include_in_metrics=false); kept to reconcile to farmdoc gross revenue $1,080. Our expected return reads $56 worse than farmdoc farmer return by design.'),
  -- operating: fertilizer split of farmdoc aggregate $229 (Normalized estimate:
  -- typical central IL corn N:P:K cost shares ~61/24/15)
  ('cost', 'nitrogen',           'operating',  140.0, true,
   'Split of farmdoc Fertilizers $229 (Normalized estimate). ~180 lb N/acre. Primary nitrogen_shock exposure.'),
  ('cost', 'phosphorus',         'operating',   55.0, true,
   'Split of farmdoc Fertilizers $229 (Normalized estimate).'),
  ('cost', 'potash',             'operating',   34.0, true,
   'Split of farmdoc Fertilizers $229 (Normalized estimate).'),
  ('cost', 'chemicals',          'operating',  112.0, true, 'farmdoc Pesticides.'),
  ('cost', 'seed',               'operating',  123.0, true, null),
  ('cost', 'drying',             'operating',   20.0, true, null),
  ('cost', 'storage',            'operating',    9.0, true, null),
  ('cost', 'crop_insurance',     'operating',   28.0, true, null),
  ('cost', 'machinery_repairs',  'operating',   42.0, true, 'farmdoc Machine repair.'),
  ('cost', 'diesel_fuel',        'operating',   24.0, true, 'farmdoc Fuel and oil. Diesel driver exposure (~6 gal/acre).'),
  ('cost', 'hired_labor',        'operating',   28.0, true, null),
  ('cost', 'interest_operating', 'operating',   37.0, true,
   'farmdoc Interest (non-land). In operating cost per Ledger Math; EXCLUDED from operating capital base to avoid double-counting cost of capital.'),
  -- overhead
  ('cost', 'machine_hire_lease',   'overhead',  22.0, true, null),
  ('cost', 'utilities',            'overhead',   6.0, true, null),
  ('cost', 'light_vehicle',        'overhead',   2.0, true, null),
  ('cost', 'building_repair_rent', 'overhead',   6.0, true, null),
  ('cost', 'farm_insurance',       'overhead',  14.0, true, null),
  ('cost', 'misc_overhead',        'overhead',  10.0, true, null),
  -- ownership
  ('cost', 'machinery_depreciation', 'ownership', 80.0, true, null),
  ('cost', 'building_depreciation',  'ownership', 16.0, true, null),
  -- land
  ('cost', 'land_rent', 'land', 327.0, true, 'farmdoc average cash rent, central IL high-productivity.')
) as v(line_type, category, cost_class, amount, in_metrics, notes);

-- ---------------------------------------------------------------------------
-- Ledger lines — SOYBEANS (soybeans-after-corn, $/acre)
-- ---------------------------------------------------------------------------
insert into enterprise_ledger_lines
  (ledger_id, line_type, category, cost_class, unit, amount_per_acre, include_in_metrics, notes)
select l.id, v.line_type, v.category, v.cost_class, 'USD_PER_ACRE', v.amount, v.in_metrics, v.notes
from enterprise_ledgers l
join crops c on c.id = l.crop_id and c.code = 'SOY'
cross join (values
  ('revenue', 'soybean_revenue',     null,         790.0, true,
   'farmdoc crop revenue = 76 bu x $10.40. Engine metric recomputes as yield x smoothed price.'),
  ('revenue', 'government_payments', null,          56.0, false,
   'ARC/PLC projected payment (farmdoc). EXCLUDED from Expected Revenue metric; reconciles to farmdoc gross revenue $846.'),
  -- operating: fertilizer split of farmdoc aggregate $66 — soybeans fix their
  -- own nitrogen, so the nitrogen line is explicitly $0 (nitrogen_shock => ~neutral).
  ('cost', 'nitrogen',           'operating',    0.0, true,
   'Soybeans are a legume and fix their own nitrogen — $0 by agronomy, kept explicit so nitrogen shocks compute to zero soy impact (TEST_SCENARIOS).'),
  ('cost', 'phosphorus',         'operating',   40.0, true,
   'Split of farmdoc Fertilizers $66 (Normalized estimate).'),
  ('cost', 'potash',             'operating',   26.0, true,
   'Split of farmdoc Fertilizers $66 (Normalized estimate).'),
  ('cost', 'chemicals',          'operating',   69.0, true, 'farmdoc Pesticides.'),
  ('cost', 'seed',               'operating',   79.0, true, null),
  ('cost', 'drying',             'operating',    0.0, true, 'No drying cost for soybeans (farmdoc).'),
  ('cost', 'storage',            'operating',    4.0, true, null),
  ('cost', 'crop_insurance',     'operating',   11.0, true, null),
  ('cost', 'machinery_repairs',  'operating',   35.0, true, 'farmdoc Machine repair.'),
  ('cost', 'diesel_fuel',        'operating',   20.0, true, 'farmdoc Fuel and oil. Diesel driver exposure (~4.5 gal/acre).'),
  ('cost', 'hired_labor',        'operating',   25.0, true, null),
  ('cost', 'interest_operating', 'operating',   33.0, true,
   'farmdoc Interest (non-land). In operating cost; excluded from operating capital base.'),
  ('cost', 'machine_hire_lease',   'overhead',  19.0, true, null),
  ('cost', 'utilities',            'overhead',   5.0, true, null),
  ('cost', 'light_vehicle',        'overhead',   2.0, true, null),
  ('cost', 'building_repair_rent', 'overhead',  10.0, true, null),
  ('cost', 'farm_insurance',       'overhead',  15.0, true, null),
  ('cost', 'misc_overhead',        'overhead',  12.0, true, null),
  ('cost', 'machinery_depreciation', 'ownership', 74.0, true, null),
  ('cost', 'building_depreciation',  'ownership', 15.0, true, null),
  ('cost', 'land_rent', 'land', 327.0, true, 'farmdoc average cash rent, central IL high-productivity.')
) as v(line_type, category, cost_class, amount, in_metrics, notes);

-- ---------------------------------------------------------------------------
-- Ledger assumptions (yield, price, usage rates) — sourced
-- ---------------------------------------------------------------------------
insert into ledger_assumptions (ledger_id, assumption_type, value, unit, source, confidence)
select l.id, v.atype, v.val, v.unit, v.src, v.conf
from enterprise_ledgers l
join crops c on c.id = l.crop_id and c.code = 'CORN'
cross join (values
  ('expected_yield', 241.0, 'BUSHELS_PER_ACRE', 'farmdoc 2026 budgets (rev. Jan 2026), central IL high-productivity, corn-after-soybeans', 'High confidence'),
  ('expected_price',   4.25, 'USD_PER_BUSHEL',  'farmdoc 2026 budgets price assumption — initial smoothed-price stand-in until derived metrics exist (Phase 6)', 'Seeded demo data'),
  ('nitrogen_application_rate', 180.0, 'LB_PER_ACRE', 'Typical central IL corn-after-soybeans rate, consistent with U of I MRTN guidance (~160-200)', 'Medium confidence'),
  ('diesel_usage', 6.0, 'GALLON_PER_ACRE', 'farmdoc machinery cost estimates, corn tillage+plant+harvest', 'Medium confidence')
) as v(atype, val, unit, src, conf);

insert into ledger_assumptions (ledger_id, assumption_type, value, unit, source, confidence)
select l.id, v.atype, v.val, v.unit, v.src, v.conf
from enterprise_ledgers l
join crops c on c.id = l.crop_id and c.code = 'SOY'
cross join (values
  ('expected_yield', 76.0, 'BUSHELS_PER_ACRE', 'farmdoc 2026 budgets (rev. Jan 2026), central IL high-productivity, soybeans-after-corn', 'High confidence'),
  ('expected_price', 10.40, 'USD_PER_BUSHEL',  'farmdoc 2026 budgets price assumption — initial smoothed-price stand-in until derived metrics exist (Phase 6)', 'Seeded demo data'),
  ('nitrogen_application_rate', 0.0, 'LB_PER_ACRE', 'Soybeans fix their own nitrogen (legume) — no N applied', 'High confidence'),
  ('diesel_usage', 4.5, 'GALLON_PER_ACRE', 'farmdoc machinery cost estimates, soybean tillage+plant+harvest', 'Medium confidence')
) as v(atype, val, unit, src, conf);

-- ---------------------------------------------------------------------------
-- Drivers (initial 14) + metadata with deterministic materiality thresholds
-- (TEST_SCENARIOS.md urgency gates live HERE, never in Python)
-- ---------------------------------------------------------------------------
insert into drivers (name, category, affects_corn, affects_soy, description) values
  ('fertilizer',               'input_cost',      true,  true,  'N/P/K prices. Corn bears nearly all nitrogen cost; soy P/K only.'),
  ('fuel_diesel',              'input_cost',      true,  true,  'Diesel for tillage, planting, harvest, drying.'),
  ('seed',                     'input_cost',      true,  true,  'Seed cost per acre.'),
  ('chemicals',                'input_cost',      true,  true,  'Herbicides, fungicides, insecticides.'),
  ('interest_working_capital', 'capital_cost',    true,  true,  'Operating loan rates / cost of working capital.'),
  ('basis',                    'output_price',    true,  true,  'Local cash minus futures; logistics-sensitive.'),
  ('output_price',             'output_price',    true,  true,  'Futures/cash price level for corn and soybeans.'),
  ('weather_yield',            'production_risk', true,  true,  'Precipitation, heat, drought vs. critical growth stages.'),
  ('river_logistics',          'output_price',    true,  true,  'Mississippi river stage / barge rates; hits basis, soy exports hardest.'),
  ('trade_exports',            'output_price',    true,  true,  'Trade policy, tariffs, export demand shifts (soy most exposed).'),
  ('ethanol_biofuels',         'output_price',    true,  false, 'Ethanol grind demand — corn-specific.'),
  ('crop_insurance_policy',    'policy',          true,  true,  'Crop insurance terms, farm bill policy changes.'),
  ('land_rent',                'input_cost',      true,  true,  'Cash rent levels (annual reset).'),
  ('machinery_repairs',        'input_cost',      true,  true,  'Machinery, repairs, parts costs.')
on conflict (name) do nothing;

delete from driver_metadata where driver_id in (select id from drivers);

insert into driver_metadata
  (driver_id, affected_ledger_lines, signal_frequency, impact_realization_lag_days,
   decision_window, timing_relevance, elasticity_before_lockin, elasticity_after_lockin,
   confirmation_metrics, countervailing_checks, normalization_method,
   materiality_threshold, materiality_threshold_unit, default_materiality, source_confidence_required)
select d.id, v.lines, v.freq, v.lag, v.dwindow, v.timing, v.el_before, v.el_after,
       v.confirm::jsonb, v.counter::jsonb, v.norm, v.thresh, v.thresh_unit, v.def_mat, v.conf_req
from drivers d
join (values
  ('fertilizer', array['nitrogen','phosphorus','potash'], 'weekly', 30,
   'Fall through spring pre-plant purchase window', 'High before N purchase lock-in',
   'High — can switch products/timing/rate', 'Low — mostly committed',
   '["corn futures movement","local corn cash bids","natural gas price movement","fertilizer inventory levels"]',
   '["nitrogen already prepaid","natural gas price falling","fertilizer inventory high","soybean relative margin resilience"]',
   'USD_PER_TON -> USD_PER_ACRE via conversion_multipliers (application rate)',
   20.0, 'USD_PER_ACRE', 'High if >$20/acre normalized impact (TEST_SCENARIOS nitrogen_shock)', 'Confirmed observation'),
  ('fuel_diesel', array['diesel_fuel','drying'], 'weekly', 14,
   'Season-long; spikes matter most at planting/harvest', 'Medium',
   'Medium — limited substitution', 'Low',
   '["EIA No.2 diesel weekly price","WTI/crack spread movement"]',
   '["futures price support","pre-bought fuel contracts"]',
   'USD_PER_GALLON -> USD_PER_ACRE via conversion_multipliers (usage/acre)',
   10.0, 'USD_PER_ACRE', 'High if >$10/acre normalized impact (TEST_SCENARIOS diesel_spike)', 'Confirmed observation'),
  ('seed', array['seed'], 'annual', 180,
   'Winter seed ordering', 'High before order lock-in', 'Medium', 'Very low',
   '["seed company list prices","discount program changes"]', '["early-order discounts","seed plan flexibility"]',
   null, null, null, 'Medium — annual decision, long lag', 'Confirmed observation'),
  ('chemicals', array['chemicals'], 'monthly', 60,
   'Pre-season program planning', 'Medium', 'Medium', 'Low',
   '["glyphosate/glufosinate price indices","China export policy"]', '["program substitution","generic availability"]',
   null, null, null, 'Medium', 'Confirmed observation'),
  ('interest_working_capital', array['interest_operating'], 'event', 90,
   'Operating loan renewal (winter/early spring)', 'Lagged — repricing at renewal',
   'Medium — can shift borrowing mix', 'Low until renewal',
   '["actual operating loan rate movement","forward rate expectations (FRED)"]',
   '["commodity price support","farm leverage assumptions","corn vs soy working-capital intensity difference"]',
   'Rate delta x operating capital base', null, null,
   'Medium (lagged effect) — TEST_SCENARIOS strong_jobs_report', 'Confirmed observation'),
  ('basis', array['corn_revenue','soybean_revenue'], 'daily', 7,
   'Marketing/delivery windows', 'High near delivery', 'High — timing flexibility', 'Medium',
   '["local elevator bids vs futures","barge rate confirmation"]',
   '["futures offsetting move","alternative delivery points"]',
   'Directional only in v1 — basis impact depends on unsold/exposed bushels; no per-acre conversion seeded. A confirmed move still triggers the urgency price gate.',
   0.15, 'USD_PER_BUSHEL', 'High if >$0.15/bu basis move (TEST_SCENARIOS river_disruption)', 'Confirmed observation'),
  ('output_price', array['corn_revenue','soybean_revenue'], 'daily', 0,
   'Continuous marketing decisions', 'High', 'High', 'High',
   '["CBOT settlement confirmation","sustained multi-day move vs spot shock"]',
   '["counter-move in the other crop","basis offsetting futures"]',
   'Smoothed price delta x expected yield', 0.10, 'USD_PER_BUSHEL',
   'Material via smoothed price movement, not single-day spot (Guardrail 2.5/2.6); High on confirmed >$0.10/bu move', 'Confirmed observation'),
  ('weather_yield', array['corn_revenue','soybean_revenue'], 'daily', 30,
   'Critical growth stages: corn pollination (~July), soy pod fill (~Aug)', 'Stage-dependent',
   'Low — cannot re-plant late', 'None',
   '["NOAA precipitation/degree days","US Drought Monitor category change","crop condition ratings"]',
   '["forecast reversal","irrigation/soil moisture reserves","crop condition stability"]',
   'Directional only in v1 — no defensible per-event yield conversion',
   null, null, 'High during critical growth stages (TEST_SCENARIOS july_drought_risk); directional-only', 'Confirmed observation'),
  ('river_logistics', array['corn_revenue','soybean_revenue'], 'daily', 14,
   'Harvest/export season most sensitive', 'High in Sep-Nov export window',
   'Medium — alternative routing', 'Low',
   '["USACE river stage data","actual barge rate confirmation","local basis movement"]',
   '["weather forecast for river recovery","alternative transport routes","futures movement offsetting"]',
   'Directional only in v1 — routes through basis; no per-acre conversion seeded until marketing exposure is known. A confirmed >$0.15/bu basis move still triggers the urgency price gate.',
   0.15, 'USD_PER_BUSHEL', 'High if >$0.15/bu basis impact (TEST_SCENARIOS river_disruption)', 'Confirmed observation'),
  ('trade_exports', array['soybean_revenue','corn_revenue'], 'event', 30,
   'Continuous; soy export share far larger', 'High for soybeans',
   'Low — demand-side', 'Low',
   '["confirmed tariff/policy text","export sales cancellations (USDA FAS)","futures reaction"]',
   '["substitute demand (crush, other buyers)","currency moves","corn relative insulation"]',
   'Directional until confirmed price impact; then smoothed price delta x yield',
   0.10, 'USD_PER_BUSHEL', 'High on confirmed immediate price impact >= $0.10/bu (TEST_SCENARIOS soybean_trade_shock, gate aligned with ethanol scale); else directional', 'Directional only acceptable at entry'),
  ('ethanol_biofuels', array['corn_revenue'], 'weekly', 30,
   'Continuous demand-side factor', 'Medium', 'Low', 'Low',
   '["weekly ethanol grind (EIA)","implied corn price impact >= $0.10/bu","RIN prices"]',
   '["export demand offsetting","feed demand stability"]',
   'Implied price impact x expected yield',
   0.10, 'USD_PER_BUSHEL', 'High if >$0.10/bu implied price impact (TEST_SCENARIOS ethanol_demand_weakness)', 'Confirmed observation'),
  ('crop_insurance_policy', array['crop_insurance'], 'annual', 90,
   'Sign-up deadlines (March 15)', 'High near deadline', 'High before deadline', 'None after',
   '["RMA rate/term publications","farm bill text"]', '["premium subsidy changes offsetting"]',
   null, null, null, 'Medium', 'Confirmed observation'),
  ('land_rent', array['land_rent'], 'annual', 365,
   'Fall rent negotiation for next year', 'Annual reset only', 'Medium at negotiation', 'None in-season',
   '["farmdoc/ISPFMRA rent surveys"]', '["flexible lease terms","yield sharing"]',
   null, null, null, 'Low in-season; annual repricing', 'Confirmed observation'),
  ('machinery_repairs', array['machinery_repairs','machine_hire_lease'], 'monthly', 60,
   'Ongoing', 'Low', 'Medium', 'Medium',
   '["dealer parts price indices","steel prices"]', '["repair deferral","used market alternatives"]',
   null, null, null, 'Low', 'Confirmed observation')
) as v(dname, lines, freq, lag, dwindow, timing, el_before, el_after, confirm, counter, norm, thresh, thresh_unit, def_mat, conf_req)
  on v.dname = d.name;

-- ---------------------------------------------------------------------------
-- Conversion multipliers (Rule of the Conversion Table)
-- ---------------------------------------------------------------------------
delete from conversion_multipliers where source like 'SEED:%';

-- Nitrogen: anhydrous ammonia USD/ton -> USD/acre for corn.
-- price/ton / 2000 lb/ton / 0.82 N content x 180 lb N/acre => multiplier 0.109756
insert into conversion_multipliers
  (driver_id, crop_id, region_id, ledger_line_category, unit_from, unit_to,
   multiplier, method, formula, application_rate, application_rate_unit,
   source, crop_year_id, confidence)
select d.id, c.id, r.id, 'nitrogen', 'USD_PER_TON', 'USD_PER_ACRE',
       0.109756, 'linear',
       'delta_usd_per_acre = delta_usd_per_ton / 2000 lb_per_ton / 0.82 N_content * 180 lb_N_per_acre',
       180.0, 'LB_PER_ACRE',
       'SEED: Anhydrous ammonia 82% N; 180 lb N/acre typical central IL corn-after-soybeans (U of I MRTN range 160-200)',
       cy.id, 'Medium confidence'
from drivers d, crops c, regions r, crop_years cy
where d.name = 'fertilizer' and c.code = 'CORN'
  and r.name = 'Central Illinois' and r.productivity_tier = 'high' and cy.year = 2026;
-- NOTE: no soy nitrogen conversion exists on purpose — soybeans fix their own N.
-- A nitrogen price shock therefore normalizes to $0 for soy via the explicit
-- $0 nitrogen ledger line; absence of a conversion here means the engine can
-- never invent a soy N dollar impact (Guardrail 2.9).

-- Diesel: USD/gal -> USD/acre, per-crop usage.
insert into conversion_multipliers
  (driver_id, crop_id, region_id, ledger_line_category, unit_from, unit_to,
   multiplier, method, formula, application_rate, application_rate_unit,
   source, crop_year_id, confidence)
select d.id, c.id, r.id, 'diesel_fuel', 'USD_PER_GALLON', 'USD_PER_ACRE',
       v.gal, 'linear',
       'delta_usd_per_acre = delta_usd_per_gallon * ' || v.gal || ' gal_per_acre',
       v.gal, 'GALLON_PER_ACRE',
       'SEED: farmdoc machinery cost estimates, ' || v.label,
       cy.id, 'Medium confidence'
from drivers d, regions r, crop_years cy,
     (values ('CORN', 6.0, 'corn tillage+plant+harvest'),
             ('SOY',  4.5, 'soybean tillage+plant+harvest')) as v(code, gal, label)
join crops c on c.code = v.code
where d.name = 'fuel_diesel'
  and r.name = 'Central Illinois' and r.productivity_tier = 'high' and cy.year = 2026;

-- ---------------------------------------------------------------------------
-- Structured urgency inputs (migration 12): derived once from the existing
-- default_materiality prose so behavior is preserved, then read as structured
-- columns by materiality.py (no more substring-matching at runtime).
-- ---------------------------------------------------------------------------
update driver_metadata set default_urgency = 'Medium'
    where default_materiality ilike '%medium%';
update driver_metadata set is_production_risk = true
    where default_materiality ilike '%critical growth stage%';

-- ---------------------------------------------------------------------------
-- Crop critical-stage calendar (migration 12): data-driven timing gate.
-- ---------------------------------------------------------------------------
delete from crop_critical_stages where source like 'SEED:%';
insert into crop_critical_stages (crop_id, region_id, crop_year_id, stage_name, month, source, confidence)
select c.id, r.id, cy.id, v.stage, v.mon,
       'SEED: U of I agronomy — corn pollination ~July, soybean pod fill ~August', 'High confidence'
from regions r, crop_years cy,
     (values ('CORN', 'pollination', 7),
             ('SOY',  'pod_fill',    8)) as v(code, stage, mon)
join crops c on c.code = v.code
where r.name = 'Central Illinois' and r.productivity_tier = 'high' and cy.year = 2026;

-- Output-price shocks: confirmed delta_usd_per_bushel -> USD/acre via expected
-- yield. This IS the revenue ledger math (Expected Revenue = yield x price),
-- but Guardrail 2.8 requires even that multiplication to pass through an
-- explicit conversion record — no unit math in Python. One record per
-- (price-shaped driver, crop): output_price and trade_exports for both crops,
-- ethanol_biofuels corn-only (drivers.affects_soy = false).
insert into conversion_multipliers
  (driver_id, crop_id, region_id, ledger_line_category, unit_from, unit_to,
   multiplier, method, formula, application_rate, application_rate_unit,
   source, crop_year_id, confidence)
select d.id, c.id, r.id, v.line_cat, 'USD_PER_BUSHEL', 'USD_PER_ACRE',
       v.yield, 'linear',
       'delta_usd_per_acre = delta_usd_per_bushel * expected_yield (' || v.yield || ' bu/acre)',
       v.yield, 'BUSHELS_PER_ACRE',
       'SEED: Revenue ledger math, delta price x farmdoc 2026 expected yield (' || v.code || ' ' || v.yield || ' bu/acre)',
       cy.id, 'High confidence'
from regions r, crop_years cy,
     (values ('output_price',    'CORN', 241.0, 'corn_revenue'),
             ('output_price',    'SOY',   76.0, 'soybean_revenue'),
             ('trade_exports',   'CORN', 241.0, 'corn_revenue'),
             ('trade_exports',   'SOY',   76.0, 'soybean_revenue'),
             ('ethanol_biofuels','CORN', 241.0, 'corn_revenue')) as v(dname, code, yield, line_cat)
join drivers d on d.name = v.dname
join crops c on c.code = v.code
where r.name = 'Central Illinois' and r.productivity_tier = 'high' and cy.year = 2026;

commit;
