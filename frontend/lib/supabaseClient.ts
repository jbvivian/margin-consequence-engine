import { createClient } from "@supabase/supabase-js";
import type { Database } from "@/types/database";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

if (!supabaseUrl || !supabaseAnonKey) {
  throw new Error(
    "Missing NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY. Copy them from the repo-root .env."
  );
}

// Anon/publishable key only. RLS (supabase/migrations/10_enable_rls.sql)
// restricts this credential to SELECT across every table with no write
// policies — this client can never mutate deterministic engine output
// (Guardrail 8: the frontend reads finished snapshots, it never computes or
// writes them).
export const supabase = createClient<Database>(supabaseUrl, supabaseAnonKey);
