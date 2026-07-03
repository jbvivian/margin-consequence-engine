#!/usr/bin/env bash
# Recompute today's margin snapshots locally (P10-10) — the deterministic
# engine only, no ingestion, no LLM. Writes crop + rotation snapshots for
# today's date from the seeded ledgers and whatever derived price metrics
# already exist (the smoothing waterfall carries forward real prices if any).
#
# For ingestion + engine together, use: python3 -m backend.ingestion.run_all
#
# Runs against the linked Supabase DB (DATABASE_URL in .env). Requires the
# Python env with project deps active.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m backend.run_engine
