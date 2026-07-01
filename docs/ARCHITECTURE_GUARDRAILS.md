# Architecture Guardrails

**Central Illinois Corn/Soybean Margin Consequence Engine**

This is the canonical source for the engine's non-negotiable design rules. Every Claude Code prompt should reference this document. If a change to a definition here is ever made in conversation, it must be written back here before it is treated as locked — drift between this document and the build is the single failure mode this file exists to prevent.

## 1. Product identity

This application is a ledger-first consequence engine for a 50/50 corn/soybean rotation on high-productivity central Illinois farmland. It tracks how external signals affect corn margin posture, soybean margin posture, the corn-versus-soybean return spread, return on operating capital, input-cost exposure, output-price exposure, basis and logistics pressure, weather and yield risk, trade and policy exposure, and risk-adjusted rotation incentives.

It is **not** a generic agriculture dashboard, news tracker, chatbot, or RAG-over-documents app.

Core question the product answers: *What changed, which crop economics does it affect, how material is it, when does it matter, what could offset it, and does it change the relative posture of corn versus soybeans?*

## 2. Core design principles

**2.1 Ledger-first.** The enterprise ledger governs what matters. External signals are only relevant if they map to a crop, driver, ledger line, timing window, margin effect, or verification metric. The system must not begin by summarizing articles.

Correct order: crop/rotation ledger → driver ontology → raw observations → normalized or directional pressure → deterministic gates → countervailing checks → structured consequence map → narrative explanation.

Incorrect order: article → LLM summary → plausible interpretation → dashboard.

**2.2 Rotation-first.** The primary system is a central Illinois corn/soybean rotation, not two unrelated crop monitors. Corn and soybeans must always be shown side by side, comparing expected return per acre, pivot distance, return on operating capital, raw return spread, ROI spread, and risk-adjusted rotation posture. The distinctive value is not "corn pressure" or "soybean pressure" in isolation — it is the changing relative posture between the two crops.

**2.3 Raw observations are immutable.** Cash grain bids, diesel price, fertilizer price, interest-rate proxies, weather indicators, basis observations, and source events must be stored as observed and never overwritten by smoothed, normalized, summarized, or LLM-interpreted values.

**2.4 Derived metrics are recalculable.** 7-day averages, 14-day EMAs, VWAP, spot shocks, pivot distance, return spread, ROI spread, materiality gates, and urgency status are stored separately from raw observations and can be recalculated when formulas, thresholds, or assumptions change.

**2.5 Smoothed prices drive margin calculations.** The Margin Map and Pivot Indicator use smoothed prices, not raw daily spot prices. Preferred order: VWAP (if volume data is available) → 14-day EMA → 7-day rolling average → raw daily value, only when no alternative exists and clearly flagged. Daily spot moves may create Signal Cards but must not reclassify the whole margin posture unless confirmed or sustained.

**2.6 Spot shocks are separate from structural posture.** A sharp daily movement is a signal, not automatically a change in the margin map. The system distinguishes daily spot shock, confirmed trend, structural margin pressure, and crop-specific decision relevance.

**2.7 Shared events are processed once.** A shared macro event (river disruption, diesel spike, jobs report, rate shift, trade-war announcement, drought alert, fertilizer shock, export-policy change) is processed once, then split into crop-specific impact vectors. No separate, independent narratives for corn and soybeans from the same event.

Correct structure: source event → event-driver impact → crop-specific impact vectors → rotation-level consequence.

**2.8 Normalize where defensible.** Convert signals into dollars per acre using explicit assumptions, conversion multipliers, units, formulas, and sources — never hardcoded in Python.

> **Rule of the Conversion Table.** All conversions must pass through explicit records in the single `conversion_multipliers` table, each carrying source unit, target unit, crop, region, driver, ledger line, application rate or usage assumption, a multiplier or an explicit `method`/`formula` for non-linear cases, source, crop year, and confidence level. A fertilizer price in USD/ton must never be applied directly to a crop ledger — it must pass through a conversion record translating it into USD/acre using the crop-specific application rate. If a valid conversion record is missing, stale, low-confidence, or inapplicable, the system defaults to **Directional Pressure Only**. The conversion path is preserved in the audit trail.

**2.9 No fake precision.** Trade-war headlines, early geopolitical escalation, policy rumors, unconfirmed export disruption, broad weather outlooks, and unconfirmed narrative commentary are classified as directional pressure with verification metrics listed — never assigned an invented dollar impact.

**2.10 Deterministic gates before LLM explanation.** Materiality, pivot sensitivity, timing relevance, confirmation status, and urgency are calculated in code before any LLM call. The LLM never decides whether a signal is high urgency, whether it's material, whether corn or soybeans are favored, whether an action status is justified, or whether a dollar impact exists. The LLM explains a structured result; it does not replace the deterministic engine.

**2.11 The LLM explains only.** The LLM layer receives structured inputs (source event, driver classification, crop-specific impact vectors, normalized impacts, deterministic gates, countervailing checks, source evidence, caveats, verification metrics) and outputs plain-English explanation, why it matters, what could offset it, what to watch next, and confidence caveats. It must not alter deterministic urgency, materiality, or margin calculations.

**2.12 Return per acre is not enough.** The system always compares corn and soybeans on both expected return per acre and return on operating capital. Corn may win on raw return per acre while soybeans win on capital efficiency. Mixed posture states (e.g., "corn favored on raw margin, soybeans favored on capital efficiency") are valid and expected outputs, not edge cases.

## 3. Canonical pipeline

Ingest raw observation or source event → store immutable raw record → classify source type and driver relevance → pull relevant crop and rotation ledger → pull driver metadata → normalize into dollars per acre where defensible (else classify directional pressure) → apply deterministic materiality gate → apply timing relevance gate → apply pivot sensitivity gate → check confirmation metrics → check countervailing signals → create crop-specific impact vectors → create or update rotation snapshot → generate structured consequence map → generate narrative explanation if needed → store audit trail.

## 4. Required comparison metrics

**Each crop margin snapshot supports:** crop ID, region ID, crop year, expected yield, smoothed price, expected revenue per acre, operating cost per acre, operating capital base, total cost per acre, expected return per acre, margin buffer, pivot distance, return on operating capital, urgency status, confidence level, calculation timestamp.

**Each rotation margin snapshot supports:** rotation ID, corn expected return per acre, soybean expected return per acre, raw return spread, corn ROI, soybean ROI, ROI spread, rotation materiality delta, rotation posture, risk-adjusted rotation posture, soy:corn price ratio, ratio divergence flag, summary status, calculation timestamp.

## Ledger Math Definitions

**Total Cost Per Acre** — The sum of operating costs, allocated ownership costs, overhead costs, and land rent, based on the selected enterprise ledger.

**Operating Cost Per Acre** — The sum of direct crop operating costs: seed, fertilizer, chemicals, fuel, repairs, drying, storage, crop insurance, hired labor, and interest on operating capital where the source ledger includes it. Excludes land rent, fixed overhead, and machinery depreciation unless explicitly classified otherwise in the source ledger.

**Operating Capital Base** — The working-capital-intensive portion of operating cost used for capital-efficiency comparison. By default: seed, fertilizer, chemicals, fuel, repairs, hired labor, drying, storage, and crop insurance. Excludes land rent, fixed overhead, machinery depreciation, and may exclude interest expense to avoid double-counting the cost of capital.

**Expected Revenue Per Acre** — Expected yield × smoothed crop price. Government commodity payments (e.g., ARC/PLC) and crop insurance proceeds are **not** part of this metric: they are carried as ledger lines flagged `include_in_metrics = false`, kept for reconciliation against published budgets (e.g., farmdoc gross revenue) and the audit trail, but excluded from Expected Revenue and Expected Return calculations. Comparisons against farmdoc's "farmer return" will therefore differ by exactly the flagged amounts — that difference is deliberate and auditable, not an error.

**Expected Return Per Acre** — Expected revenue per acre minus **total** cost per acre, adjusted by normalized shock impacts where applicable. The headline profit number.

**Margin Buffer** — Expected revenue per acre minus **operating** cost per acre. Represents the cushion above the cash/variable-cost floor: how far revenue can fall before the enterprise fails to cover operating cash costs. Distinct from Expected Return Per Acre, which nets against total cost (operating cost plus land rent, overhead, and machinery depreciation).

**Pivot Distance** — The price movement, in dollars per bushel, required in a given crop to drive the corn-soybean raw return spread to zero (the distance to rotation crossover). Computed per crop:
- Corn Pivot Distance = −(Raw Return Spread) ÷ Corn Expected Yield
- Soybean Pivot Distance = (Raw Return Spread) ÷ Soybean Expected Yield

Signed: negative means that crop's price must fall to reach crossover, positive means it must rise. Because pivot distance depends on the other crop's return, it cannot be finalized until both crops' returns are computed at the rotation level — no crop snapshot is final in isolation.

**Return on Operating Capital** — Expected return per acre ÷ operating capital base.

**Raw Return Spread** — Corn expected return per acre minus soybean expected return per acre.

**ROI Spread** — Corn return on operating capital minus soybean return on operating capital.

**Soy:Corn Price Ratio** — Smoothed soybean price ÷ smoothed corn price. A secondary reference metric only, compared against a tunable `ratio_pivot_reference` threshold (default ~2.5, stored in `rotation_thresholds` with source, crop year, and confidence — never hardcoded). Never co-equal with the return/ROI posture; used to compute the divergence flag.

**Ratio Divergence Flag** — Fires when the soy:corn price ratio signal disagrees with the engine's cost-aware posture. Diagnostic, not decisional: divergence indicates a cost-side driver (not price) is moving the rotation.

## 5. Required driver metadata

Every driver includes: driver name, driver category, affected ledger lines, crop relevance, signal frequency, impact realization lag, decision window, timing relevance, elasticity before lock-in, elasticity after lock-in, confirmation metrics, countervailing checks, normalization method (if available), default materiality assumptions, source confidence requirements.

**Initial drivers:** fertilizer, fuel/diesel, seed, chemicals, interest/working capital, basis, output price, weather/yield, river/logistics, trade/exports, ethanol/biofuels, crop insurance/policy, land rent, machinery/repairs.

## 6. Materiality rules

Materiality is calculated before narrative explanation. A signal may be material because of large driver cost share, large normalized dollar-per-acre impact, narrow pivot distance, an active decision window, confirmed market movement, a strong effect on the corn/soybean spread, or a strong effect on return on operating capital. Materiality must never be assigned because a headline sounds dramatic.

## 7. Countervailing signal requirement

Every negative pressure signal includes countervailing checks.

- **Fertilizer shock** — corn futures movement, local corn cash bids, nitrogen already prepaid, natural gas price movement, fertilizer inventory, soybean relative margin resilience.
- **River disruption** — local basis movement, futures movement, alternative transport routes, weather forecast for river recovery, actual barge rate or logistics confirmation.
- **Interest-rate pressure** — actual operating loan rate movement, forward rate expectations, commodity price support, farm leverage assumptions, difference between corn and soybean working-capital intensity.

## 8. UI rules

The frontend reads from deterministic snapshots and structured records only. It must never calculate pivot distance, materiality, urgency, rotation posture, ROI spread, normalized impact, or the consequence map itself — only display the latest accepted state.

**Primary screens:** Rotation Margin Map, Driver Pressure Board, Signal Detail Page, Weekly Brief Page.

## 9. Data quality and confidence

Every assumption and derived result carries confidence/source-quality information: High confidence, Medium confidence, Low confidence, Proxy data, Manual input, Seeded demo data, Confirmed observation, Directional only, Normalized estimate. The demo must clearly distinguish real data, seeded data, manual data, proxy data, LLM-generated explanation, and deterministic calculation.

## 10. What the system must not do

Browse freely and summarize agriculture news without ledger context; let the LLM decide urgency; treat raw spot prices as structural margin posture; combine raw observations and smoothed metrics in one field; create separate duplicated narratives for one shared source event; invent dollar-per-acre impacts without explicit conversion logic; hide assumptions; present scenario outputs as predictions; optimize acreage decisions as if it has full farm-level constraints; claim commercial-grade accuracy in the prototype phase.

## 11. Prototype definition of done

Load central Illinois high-productivity corn and soybean ledgers; represent a 50/50 rotation; store raw price observations separately from derived metrics; calculate smoothed prices, expected revenue per acre, expected return per acre, margin buffer, pivot distance, and return on operating capital; compare raw return spread and ROI spread; produce risk-adjusted rotation posture plus the soy:corn ratio reference and divergence flag; process one shared event and split it into corn/soybean impact vectors; normalize at least one input shock into dollars per acre; classify at least one directional-only signal without fake precision; apply deterministic urgency gates; display the Rotation Margin Map, Driver Pressure Board, and Signal Detail Page; generate one Weekly Brief from structured outputs; show source, assumption, and confidence trace.

## 12. Build sequence rule

Architecture guardrails → SQL schema and seed data → Pydantic schemas → deterministic calculation engine → normalization and materiality tests → snapshot writer → minimal UI reading snapshots → first ingestion workers → shared event processing → RAG explanation layer → weekly brief generator → demo hardening.

Do not build the LLM narrative layer before the deterministic engine works. Do not build the frontend before the snapshot layer exists. Do not add large-scale ingestion before seeded scenarios pass.

Build the consequence engine as a deterministic, testable system first. LLMs may later explain, summarize, or help retrieve evidence, but they must not substitute for the schema, rules, calculations, validation, or tests that produce the core consequence output.

## 13. Enforcement mechanisms

Each guardrail above maps to a concrete mechanism that Claude Code must implement so the rule is checkable, not just stated.

| # | Rule | Enforcement |
|---|---|---|
| 1 | Ledger-first | Every Claude Code prompt references this rule. |
| 2 | Rotation-first | UI always shows both crops together. |
| 3 | Raw observations are immutable | `price_observations` table is append-only. |
| 4 | Derived metrics are recalculable | Separate `price_derived_metrics` table. |
| 5 | Smoothed prices drive margin | Engine uses derived metrics, not raw observations. |
| 6 | Spot shocks are separate | Signal Cards reference daily deltas separately from the Pivot Indicator. |
| 7 | Shared events process once | `event_processor.py` enforces single processing per event. |
| 8 | Normalize where defensible | `normalization.py` reads from the `conversion_multipliers` table only; no hardcoded unit math. |
| 9 | No fake precision | Directional-pressure enums plus confidence labels; engine cannot emit a dollar value without a valid conversion record. |
| 10 | Deterministic gates first | `materiality.py` applies explicit thresholds before any LLM call is made. |
| 11 | LLM explains only | `signal_processor.py` receives pre-calculated urgency and may not overwrite it. |
| 12 | Return plus capital efficiency | `engine.py` always calculates both return per acre and return on operating capital. |
