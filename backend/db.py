"""Supabase client helpers.

Two clients, deliberately separate:

- `get_client()`     — service_role key. Bypasses RLS. Used by backend
                        processes that write deterministic engine output
                        (snapshot_writer, event_processor, ingestion workers).
- `get_anon_client()` — anon/public key. Used wherever code should be held to
                        the same read access the frontend has (Guardrail 8:
                        the frontend only ever reads finished snapshots).

Never import the service-role client into anything that runs in a browser
context.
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
