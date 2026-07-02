# Source Registry

Every external data source the engine is permitted to ingest from, with intended use, access method, and confidence tier. A source not listed here should not be wired into the engine without first being added here — this list is the gate, not a changelog.

## Price and market data

| Source | Provides | Access | Auth | Cadence | Confidence tier |
|---|---|---|---|---|---|
| USDA AMS Market News | Cash grain bids, local basis (Illinois Grain Bids, report 3192) | MARS/MyMarketNews API (`marsapi.ams.usda.gov`) | Free API key required (verified: every MARS endpoint, incl. `/help`, returns 403 without one — corrected from an earlier "None" entry) | Daily | Confirmed observation |
| CME/CBOT futures (corn ZC, soybean ZS) | Futures settlement prices — basis for smoothed price derivation (EMA, 7-day average) | Delayed quotes free; bulk historical typically licensed | None for delayed; license for bulk | Daily (settlement) | Confirmed observation |
| EIA (U.S. Energy Information Administration) | No. 2 diesel retail price (drives the fuel/diesel driver) | Public API | Free API key required | Weekly | Confirmed observation |

## Cost and production data

| Source | Provides | Access | Auth | Cadence | Confidence tier |
|---|---|---|---|---|---|
| University of Illinois farmdoc | Itemized central Illinois corn/soybean cost budgets by productivity tier (fertilizer, pesticide, seed, drying, machinery depreciation, power, overhead) — the primary source for the cost side of the central IL ledger and conversion table | Published spreadsheets/PDFs, no API | None | Updated periodically through the year, annual full revision | High confidence (published, citable methodology) |
| USDA NASS QuickStats | Yield estimates, planted/harvested acreage | Public API | Free API key required | In-season updates, annual final | Confirmed observation |
| USDA ERS Commodity Costs and Returns | National/regional cost-of-production estimates, used as a cross-check against farmdoc's county-level numbers | Public, downloadable XLSX/CSV | None | Periodic revision | Confirmed observation (cross-check only, not primary) |
| Fertilizer price (manual/CSV) | Nitrogen, phosphorus, potash prices — feeds the fertilizer driver and the `nitrogen_shock` test scenario | No reliable free public API for regional fertilizer pricing exists; entered manually or via CSV import (DTN/Profercy-style indices, or farmdoc's published price series) per `fertilizer_manual.py` (Phase 6) | None (manual) | Manual, as available | Manual input — flag accordingly, never treat as Confirmed observation |
| Interest-rate proxy (Federal Reserve / FRED) | Operating loan rate proxy — feeds the interest/working-capital driver and the `strong_jobs_report` test scenario | Public API (FRED) | Free API key required | Weekly/as released | Confirmed observation |

## Weather and logistics

| Source | Provides | Access | Auth | Cadence | Confidence tier |
|---|---|---|---|---|---|
| U.S. Drought Monitor (USDM) | Drought category by county (`weather_yield` driver's confirmation metric) | Public REST API (`usdmdataservices.unl.edu`) | None (verified keyless) | Weekly (published Thursdays) | Confirmed observation |
| NOAA Climate Data Online (CDO) | Precipitation, degree days | Public API | Free token required (verified — corrected from an earlier "None" entry) | Daily | Not yet wired in; USDM covers the driver's actual confirmation metric for v1 |
| U.S. Army Corps of Engineers | Mississippi River stage/level data, feeds the river/logistics driver | Public | None | Daily | Confirmed observation |

## Auth corrections (Phase 6)

Two rows above were corrected from an earlier draft that listed "None" for auth. Building the actual Phase 6 ingestion workers surfaced the truth by testing live: USDA AMS's modern API (MARS/MyMarketNews) returns 403 on every endpoint, including its own help page, without a key; NOAA's Climate Data Online API documents a required token outright. Neither was caught earlier because Phase 0–5 never made a live external call — this is the first phase that does. U.S. Drought Monitor's separate, keyless REST service was substituted for NOAA CDO because it directly serves the one confirmation metric `driver_metadata` actually specifies for `weather_yield` (drought category), so v1 ships without blocking on a NOAA token; CDO remains available as a future addition once precipitation/degree-day data is needed for something more than confirmation.

## Macro and event sources (v1: manually curated)

Per Guardrail 10 ("must not browse freely and summarize agriculture news without ledger context"), source events in v1 are **hand-entered**, not auto-ingested. A source event is only created when it can be mapped to a specific driver and ledger line at entry time. Candidate outlets for manually curated events: USDA WASDE and Crop Progress reports, Reuters/AP agriculture wire, Federal Reserve releases (for the interest-rate driver). Automated ingestion of these is out of scope until Phase 6 (First Ingestion Workers) at the earliest, and shared-event processing (Phase 7) must exist before any automated source is added here as "approved."

## Notes on the smoothing waterfall and source limits

Guardrail 2.5 specifies VWAP → 14-day EMA → 7-day average → raw (flagged) as the smoothing preference order. True volume-weighted average price for regional cash grain is not reliably available from free public sources — expect the engine to run primarily on EMA/7-day-average in practice, with VWAP used only where a source genuinely provides volume data (e.g., certain CME futures feeds). This is a known, accepted gap, not a bug — the waterfall's `raw, flagged` fallback exists precisely so the system is honest when a higher tier isn't available, per Guardrail 2.9 (no fake precision).

## Adding a new source

A new source may only be added to this registry — and only then wired into a conversion record — once it has: a defined access method, an auth/cost note, an update cadence, an assigned confidence tier, and an explicit mapping to at least one driver or ledger line. Sources without an assigned confidence tier must not feed a `crop_margin_snapshot` calculation.
