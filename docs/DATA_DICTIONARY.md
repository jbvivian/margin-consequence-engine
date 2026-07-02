# Data Dictionary

Defines every entity, ledger concept, driver, and metric used by the engine. This document is downstream of `ARCHITECTURE_GUARDRAILS.md` — if a definition here ever conflicts with that file, the guardrails doc wins and this file is wrong.

## Core entities

| Entity | Definition |
|---|---|
| Region | A geography the engine models. MVP scope: central Illinois, high-productivity tier only. |
| Crop | Corn or soybeans. MVP scope: exactly these two. |
| Crop Year | A single growing/marketing year (e.g., 2026). |
| Rotation System | A defined crop allocation for a region (MVP: 50/50 corn/soybean, central Illinois). |
| Enterprise Ledger | The baseline economic model — revenue and cost line items — for one crop, one region, one crop year. Without it the engine knows a price changed but cannot say what that means for per-acre economics. |
| Ledger Line Item | A single revenue or cost line within an enterprise ledger (e.g., nitrogen, diesel, land rent). |
| Driver | A category of external signal that can move a ledger line (fertilizer, fuel, weather, trade policy, etc.). |
| Conversion Multiplier | The explicit, sourced record — in the single `conversion_multipliers` table, which carries a `method`/`formula` column for non-linear cases — that translates a raw signal in its native unit into a dollar-per-acre ledger impact. Never hardcoded — see Guardrail 2.8. |
| Source Event | A single observed external occurrence (a price move, a headline, a report). Processed once, then split per Guardrail 2.7. |
| Crop-Specific Impact Vector | The result of applying one source event to one crop's ledger — magnitude, direction, confidence. |
| Consequence | A structured, classified output: affected entity, direction, severity, time horizon, confidence, evidence, assumptions, alternative explanations, recommended review action. |
| Evidence Record | The sourced justification behind a consequence or a derived metric. |
| Confidence Rating | High / Medium / Low / Proxy / Manual / Seeded / Confirmed / Directional-only / Normalized-estimate (Guardrail 9). |

## Enterprise ledger line items (MVP)

Revenue: `corn_revenue`, `soybean_revenue`, `government_payments` (ARC/PLC — `include_in_metrics = false`; reconciles to source gross revenue but excluded from Expected Revenue Per Acre, see Ledger Math).

Cost, `cost_class = operating`: `nitrogen`, `phosphorus`, `potash`, `chemicals`, `seed`, `drying`, `storage`, `crop_insurance`, `machinery_repairs`, `diesel_fuel`, `hired_labor`, `interest_operating`.

Cost, `cost_class = overhead`: `machine_hire_lease`, `utilities`, `light_vehicle`, `building_repair_rent`, `farm_insurance`, `misc_overhead`.

Cost, `cost_class = ownership`: `machinery_depreciation`, `building_depreciation`.

Cost, `cost_class = land`: `land_rent`.

This is the granular category set actually seeded from the farmdoc budget line items (`enterprise_ledger_lines.category`), not a summary — it supersedes any earlier abbreviated list. Each line item carries a unit, a quantity, a price, and — where applicable — a conversion multiplier connecting it back to a raw observation.

## Ledger math (full definitions in `ARCHITECTURE_GUARDRAILS.md` — summarized here for quick lookup)

| Metric | Formula | Notes |
|---|---|---|
| Total Cost Per Acre | operating cost + ownership cost + overhead + land rent | |
| Operating Cost Per Acre | seed + fertilizer + chemicals + fuel + repairs + drying + storage + crop insurance + hired labor (+ operating interest if in source ledger) | Excludes land rent, fixed overhead, machinery depreciation |
| Operating Capital Base | seed + fertilizer + chemicals + fuel + repairs + hired labor + drying + storage + crop insurance | Excludes land rent, fixed overhead, machinery depreciation; may exclude interest to avoid double-counting |
| Expected Revenue Per Acre | expected yield × smoothed price | Gov't payments (ARC/PLC) & insurance proceeds excluded — carried as `include_in_metrics = false` ledger lines for reconciliation only |
| Expected Return Per Acre | expected revenue per acre − **total** cost per acre, shock-adjusted | Headline profit number |
| Margin Buffer | expected revenue per acre − **operating** cost per acre | Cushion above the cash/variable-cost floor |
| Pivot Distance (corn) | −(Raw Return Spread) ÷ corn expected yield | $/bu corn must move to reach crossover |
| Pivot Distance (soy) | (Raw Return Spread) ÷ soybean expected yield | $/bu soybeans must move to reach crossover |
| Return on Operating Capital | expected return per acre ÷ operating capital base | |
| Raw Return Spread | corn expected return per acre − soybean expected return per acre | |
| ROI Spread | corn ROI − soybean ROI | |
| Soy:Corn Price Ratio | smoothed soybean price ÷ smoothed corn price | Subordinate reference only |
| Ratio Divergence Flag | fires when the price-ratio signal disagrees with engine posture | Diagnostic, not decisional |

## Units

| Unit | Used for |
|---|---|
| USD_PER_BUSHEL | Corn and soybean cash/futures prices, pivot distance |
| USD_PER_TON | Fertilizer prices (raw observation) |
| USD_PER_GALLON | Diesel prices |
| USD_PER_ACRE | All normalized ledger impacts — the common output unit of the conversion table |
| LB_PER_ACRE | Application rates (e.g., nitrogen per acre) |
| GALLON_PER_ACRE | Application rates (e.g., diesel usage per acre) |
| BUSHELS_PER_ACRE | Expected yield |
| PERCENT | Return on operating capital, interest rates |

Raw observations arrive in source-native units (USD_PER_TON, USD_PER_GALLON, etc.) and are never applied directly to a ledger — they must pass through a conversion record into USD_PER_ACRE, per Guardrail 2.8.

## Drivers (initial set)

Fertilizer, fuel/diesel, seed, chemicals, interest/working capital, basis, output price, weather/yield, river/logistics, trade/exports, ethanol/biofuels, crop insurance/policy, land rent, machinery/repairs.

Each driver record carries: name, category, affected ledger lines, crop relevance (corn / soy / both), signal frequency, impact realization lag, decision window, timing relevance, elasticity before/after lock-in, confirmation metrics, countervailing checks, normalization method (if available), default materiality assumptions, source confidence requirements.

## Consequence types

Margin pressure, revenue risk, yield risk, input cost pressure, working capital pressure, rotation/acreage incentive, capital efficiency/ROI shift, logistics disruption, basis movement, demand shift, supply constraint, policy exposure, timing risk, contracting risk, insurance relevance, operational decision point, monitoring requirement.

## Schema-to-entity map

This is the bridge between the conceptual entities above and the actual Postgres tables (full DDL lives in the migration files under `/supabase/migrations`, sequenced per `BUILD_SEQUENCE.md`).

| Table | Category | Maps to entity |
|---|---|---|
| `regions` | Core | Region |
| `crops` | Core | Crop |
| `crop_years` | Core | Crop Year |
| `rotation_systems` | Core | Rotation System |
| `rotation_crop_members` | Core | Rotation System ↔ Crop allocation weights |
| `rotation_thresholds` | Core | Configurable posture/pivot thresholds (`ratio_pivot_reference`, `posture_neutral_band_return_per_acre`, `posture_neutral_band_roi`, `posture_neutral_band_buffer`), with source, crop year, confidence |
| `crop_critical_stages` | Core | Yield-critical growth-stage months per crop/region/crop year (corn pollination ~Jul, soy pod fill ~Aug); data-driven timing gate |
| `enterprise_ledgers` | Ledger | Enterprise Ledger (header) |
| `enterprise_ledger_lines` | Ledger | Ledger Line Item |
| `ledger_assumptions` | Ledger | Yield/price/cost assumptions and sources |
| `drivers` | Driver | Driver |
| `driver_metadata` | Driver | Driver timing, lag, materiality, decision windows |
| `conversion_multipliers` | Driver | Conversion Multiplier (Rule of the Conversion Table); carries a `method`/`formula` column for non-linear conversions |
| `price_series` | Time Series | Named raw time series |
| `price_observations` | Time Series | Raw, immutable observation (Guardrail 2.3) |
| `price_derived_metrics` | Time Series | 7-day avg, 14-day EMA, spot shock, basis (Guardrail 2.4) |
| `source_events` | Event | Source Event |
| `event_driver_impacts` | Event | Event-to-driver mapping |
| `crop_driver_impact_vectors` | Event | Crop-Specific Impact Vector |
| `consequence_maps` | Event | Consequence (structured interpretation object) |
| `crop_margin_snapshots` | Snapshot | Per-crop margin state, incl. margin buffer, pivot distance, ROI |
| `rotation_margin_snapshots` | Snapshot | Rotation-level state, incl. posture, spread, ROI spread, price ratio, divergence flag |
| `weekly_briefs` | Briefing | Generated weekly margin summaries |
| `source_audit_trail` | Briefing | Source references and logic trace per brief |

## Target actor (MVP scope)

Primary actor: the producer / farm operator. Lenders, grain elevators, insurers, and input suppliers are explicitly out of scope for v1 — each has a different economic model (repayment capacity, throughput/hedging, claim likelihood, demand timing, respectively) and modeling them simultaneously would weaken the deterministic engine. They may be modeled later, after the producer model, ledger, schema, and tests are proven.
