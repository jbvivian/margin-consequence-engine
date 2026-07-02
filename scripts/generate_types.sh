#!/usr/bin/env bash
# Regenerates frontend/types/database.ts from the live linked Supabase schema.
# Run after any migration changes the public schema.
set -euo pipefail
cd "$(dirname "$0")/.."

supabase gen types typescript --linked --schema public > frontend/types/database.ts
echo "wrote frontend/types/database.ts ($(wc -l < frontend/types/database.ts) lines)"
