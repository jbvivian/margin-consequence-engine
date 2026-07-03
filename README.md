# Central Illinois Corn/Soybean Margin Consequence Engine

A ledger-first consequence engine for a 50/50 corn/soybean rotation on high-productivity central Illinois farmland. It turns external signals (prices, weather, trade events, input costs) into deterministic, auditable changes in crop margin posture — before any LLM is involved. The LLM explains a finished, structured result; it never decides materiality, urgency, or which crop is favored.

This is not a news summarizer, chatbot, or dashboard wrapped around raw prices. See `docs/ARCHITECTURE_GUARDRAILS.md` for what it is instead, and why that distinction is enforced in code, not just in this paragraph.

## Start here

Read in this order before writing or generating any code:

1. **`docs/ARCHITECTURE_GUARDRAILS.md`** — the non-negotiable design rules. Every prompt to Claude Code should reference this.
2. **`docs/DATA_DICTIONARY.md`** — every entity, ledger line, driver, unit, and metric definition, plus the schema-to-entity map.
3. **`docs/SOURCE_REGISTRY.md`** — approved data sources, access methods, and confidence tiers. A source isn't usable until it's listed here.
4. **`docs/TEST_SCENARIOS.md`** — the seven fixtures the engine must pass.
5. **`docs/BUILD_SEQUENCE.md`** — the order to build in, and why it deliberately differs from the conceptual sequence in the original project brief.

## Core design principle

The engine is deterministic before it is articulate. Schema, ledger, deterministic rules, and tests come first. Narrative explanation comes last, and only narrates outputs the deterministic engine already produced.

## Setup

The database is a **hosted Supabase project** — this repo is already `supabase link`-ed to it, and there is no local Postgres/Docker stack (everything runs against the hosted DB).

```bash
cp .env.example .env
# fill in .env — DATABASE_URL, SUPABASE_URL/keys, and the ingestion + LLM API
# keys (annotated inline by the phase that first needs each one).

# Python (backend): install into the interpreter you'll actually run
pip install -r backend/requirements.txt

# Frontend
cd frontend && npm install
```

## Running it

```bash
# Backend tests — full suite hits the live DB (~3 min); pure subset is instant
python3 -m pytest backend/tests -q
python3 -m pytest backend/tests -m "not db" -q

# Recompute today's margin snapshots (deterministic engine only)
./scripts/run_engine_local.sh

# Full ingestion pipeline (workers → derived metrics → engine re-run)
python3 -m backend.ingestion.run_all

# Seed baseline data (re-runnable); add --with-test-events for the demo events
./scripts/seed_db.sh

# Regenerate frontend types after any migration
./scripts/generate_types.sh

# Reset the hosted DB (DESTRUCTIVE — guarded by a typed confirmation)
./scripts/reset_db.sh

# Frontend dev server
cd frontend && npm run dev
```

CI lives in `.github/workflows/`: `run_tests.yml` runs the pure suite on every push (the DB suite on manual dispatch); `ingest_prices.yml` and `run_engine.yml` are manual-dispatch only (their cron schedules are written but commented off — enable them and add the repo secrets to automate).

## Build status

Phases 0–10 complete: schema + seed, deterministic engine, tests, snapshot UI, ingestion workers, shared event processing, the LLM narrative layer, the weekly brief generator, and demo hardening. Detailed status lives in `HANDOFF.md` and the external master asset tracker.

## Repo layout

```
/docs                   Design docs (guardrails, data dictionary, sources, scenarios, sequence)
/supabase/migrations    SQL migrations 00–15, applied in order
/supabase/seed          Seed data (central IL corn/soy ledgers, test events) — re-runnable
/backend                Pydantic schemas, deterministic engine, ingestion, entrypoints
/backend/rag            The LLM boundary: narrative layer (Phase 8) + weekly brief (Phase 9)
/backend/fixtures       Test scenario fixtures (see docs/TEST_SCENARIOS.md)
/backend/tests          Pure (no-DB) + live-DB integration tests
/frontend               Next.js UI — reads deterministic snapshots only, never computes margin
/scripts                seed / reset / run-engine / generate-types helpers
/.github/workflows      CI: tests, scheduled ingestion, scheduled engine (schedules off by default)
.env.example            Required environment variables, annotated by build phase
```

## A note on scope

The MVP intentionally models one actor (the producer/farm operator), one region (central Illinois), two crops (corn, soybeans), and a small initial driver set. Other actors (lenders, elevators, insurers, input suppliers) and other regions/crops are explicitly out of scope until this single instance is proven — see `docs/DATA_DICTIONARY.md` for the reasoning. Resist the urge to generalize before this works.
