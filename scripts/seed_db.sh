#!/usr/bin/env bash
# Seed baseline reference/ledger data for the central Illinois corn/soy 2026
# rotation (P10-09). Re-runnable: the seed SQL uses ON CONFLICT DO NOTHING /
# delete-then-insert, so running it twice is a no-op, not a duplicate.
#
#   ./scripts/seed_db.sh                    # baseline seed only
#   ./scripts/seed_db.sh --with-test-events # also seed the test/demo events
#
# Runs against the linked Supabase DB (DATABASE_URL in .env). Requires the
# Python env with project deps active (see HANDOFF.md — `python3` must resolve
# to the interpreter that has psycopg/pydantic installed).
set -euo pipefail
cd "$(dirname "$0")/.."

python3 scripts/_run_sql.py supabase/seed/seed_il_corn_soy_2026.sql
echo "✓ baseline seed applied (central IL corn/soy 2026)"

if [[ "${1:-}" == "--with-test-events" ]]; then
  python3 scripts/_run_sql.py supabase/seed/seed_test_events.sql
  echo "✓ test/demo events seeded"
fi
