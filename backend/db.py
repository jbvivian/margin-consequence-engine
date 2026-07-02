"""Supabase client helpers.

Two clients, deliberately separate:

- `get_client()`     — service_role key. Bypasses RLS. Used by backend
                        processes that write deterministic engine output
                        (snapshot_writer, event_processor, ingestion workers).
- `get_anon_client()` — anon/publishable key. Row Level Security (migration 10)
                        grants this role SELECT only, on every table — there is
                        no anon write policy, so anon INSERT/UPDATE/DELETE are
                        denied by the database. This is the client whose access
                        the browser frontend gets; RLS (not convention) is what
                        holds it to read-only (Guardrail 8). Verified by the
                        RLS integration tests (test_rls.py).

Never import the service-role client into anything that runs in a browser
context — its key bypasses RLS entirely.
"""

from functools import lru_cache

from supabase import Client, create_client

from backend.config import settings


@lru_cache(maxsize=1)
def get_client() -> Client:
    """Privileged client (service_role). Backend write path."""
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


@lru_cache(maxsize=1)
def get_anon_client() -> Client:
    """Unprivileged client (anon key). Mirrors frontend read access."""
    return create_client(settings.supabase_url, settings.supabase_anon_key)
