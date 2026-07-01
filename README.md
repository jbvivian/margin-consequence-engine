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

## Local setup

```bash
cp .env.example .env
# fill in .env — see comments inline for what's needed at which build phase

# local Postgres + pgvector via Supabase CLI (recommended for dev):
supabase init
supabase start
# prints DATABASE_URL / SUPABASE_URL / keys — copy into .env

# apply migrations once they exist (Phase 1 onward):
# supabase db push
```

Nothing above is required before Phase 0 (this doc set) is committed. Database setup matters starting Phase 1.

## Build status

Tracked in the project's master asset list / dashboard (external to this repo). Current phase: **0 — Architecture Guardrails**, wrapping up with this doc set.

## Repo layout (target — not all present yet)

```
/docs                   This documentation set
/supabase/migrations    SQL migrations (00_extensions.sql … 07_briefing_schema.sql) — Phase 1
/supabase/seed          Seed data (central IL corn/soy ledgers, test events) — Phase 1
/backend                Pydantic schemas, deterministic engine, fixtures, ingestion workers
/backend/fixtures       Test scenario fixtures (see docs/TEST_SCENARIOS.md)
/frontend               Minimal UI reading snapshots only — Phase 5
.env.example            Required environment variables, annotated by build phase
```

## A note on scope

The MVP intentionally models one actor (the producer/farm operator), one region (central Illinois), two crops (corn, soybeans), and a small initial driver set. Other actors (lenders, elevators, insurers, input suppliers) and other regions/crops are explicitly out of scope until this single instance is proven — see `docs/DATA_DICTIONARY.md` for the reasoning. Resist the urge to generalize before this works.
