#!/usr/bin/env bash
# DESTRUCTIVE — reset the linked Supabase database (P10-08).
#
# This machine has no Docker / local Supabase stack, so there is only ONE
# database: the hosted project. `supabase db reset --linked` DROPS the public
# schema and re-runs every migration in supabase/migrations against it. That
# permanently destroys ALL data, including:
#   • the ~349 real ingested price observations (price_observations is
#     append-only via trigger in normal operation — a reset bypasses that by
#     dropping the table outright, so this is the ONLY way they can be lost),
#   • every snapshot, event, consequence map, narrative, and weekly brief.
#
# There is no undo. Because of this, the script refuses to run unless you
# explicitly confirm by typing the project ref, or pass --force (for CI).
#
# After a reset you will want a fresh baseline:  ./scripts/seed_db.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT_REF="vtgshxtmwfyymammaigh"  # margin-consequence-engine (see HANDOFF.md)

if [[ "${1:-}" != "--force" ]]; then
  echo "⚠️  This will PERMANENTLY DESTROY all data in the linked hosted database"
  echo "    (project ref: ${PROJECT_REF}), including the real price observations."
  echo
  read -r -p "Type the project ref to confirm, or anything else to abort: " answer
  if [[ "${answer}" != "${PROJECT_REF}" ]]; then
    echo "aborted — nothing was changed."
    exit 1
  fi
fi

echo "Resetting linked database…"
supabase db reset --linked
echo "✓ schema dropped and all migrations re-applied."
echo "  Next: ./scripts/seed_db.sh   (baseline data is NOT restored automatically)"
