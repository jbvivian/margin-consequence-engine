"""RLS / security integration tests (review finding C1/H5).

Proves the anon/publishable key — the credential a browser frontend ships —
can READ but cannot WRITE, enforced by Row Level Security (migration 10), not
by convention. Runs against the live Supabase project via the REST API.

Marked `db`; requires SUPABASE_URL + SUPABASE_ANON_KEY in .env.
"""

from decimal import Decimal

import pytest

pytest.importorskip("supabase")

from backend import data_access as da  # service-role-equivalent (direct owner conn)
from backend.db import get_anon_client

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def anon():
    try:
        client = get_anon_client()
        # sanity: the credential must at least connect
        client.table("crops").select("code").limit(1).execute()
        return client
    except Exception as e:  # pragma: no cover
        pytest.skip(f"anon Supabase client unavailable: {e}")


def test_anon_can_read_snapshots_and_reference_data(anon):
    # The UI's read path (Guardrail 8 + the audit-trail requirement).
    assert anon.table("crops").select("*").execute().data
    assert anon.table("drivers").select("*").execute().data
    # snapshot tables may be empty depending on state, but the SELECT must succeed
    anon.table("crop_margin_snapshots").select("*").limit(1).execute()
    anon.table("rotation_margin_snapshots").select("*").limit(1).execute()


def test_anon_cannot_insert(anon):
    # No anon INSERT policy exists -> WITH CHECK denies -> PostgREST errors.
    with pytest.raises(Exception):
        anon.table("rotation_thresholds").insert(
            {"threshold_type": "hack", "value": 1, "source": "x", "confidence": "Low confidence"}
        ).execute()


def test_anon_cannot_insert_observation(anon):
    # price_observations is append-only via trigger AND anon has no INSERT policy.
    with pytest.raises(Exception):
        anon.table("price_observations").insert(
            {"obs_date": "2026-01-01", "value": 1, "unit": "USD_PER_BUSHEL"}
        ).execute()


def test_anon_can_read_but_not_write_narratives(anon):
    # Phase 8 (migration 14): the UI shows narratives on the Signal Card, so
    # anon SELECT must work — but generated prose is written only by the
    # backend narrative layer; the browser credential must never be able to
    # put words in the audit trail's mouth.
    anon.table("narrative_explanations").select("*").limit(1).execute()
    # Assert the SPECIFIC denial: RLS returns SQLSTATE 42501 ("violates
    # row-level security policy"). A bare pytest.raises(Exception) would also
    # pass on the FK violation (23503) this all-zeros consequence_map_id
    # triggers — so if someone later added an anon INSERT policy, RLS would
    # permit the row, the insert would fail on the FK instead, and a loose
    # check would stay green while writes were actually open. Pinning 42501
    # makes the test fail the moment RLS stops being the thing that denies.
    with pytest.raises(Exception) as exc_info:
        anon.table("narrative_explanations").insert(
            {
                "consequence_map_id": "00000000-0000-0000-0000-000000000000",
                "explanation": "x", "why_it_matters": "x", "what_could_offset_it": "x",
                "what_to_watch_next": "x", "confidence_caveats": "x",
                "model_id": "x", "prompt_version": "x", "input_hash": "x",
            }
        ).execute()
    assert getattr(exc_info.value, "code", None) == "42501", (
        f"expected RLS denial (42501), got {getattr(exc_info.value, 'code', None)}: "
        f"{exc_info.value}"
    )


def test_anon_update_changes_nothing(anon):
    # UPDATE under RLS with no policy is a silent no-op (USING filters to zero
    # rows), never a mutation. Confirm the value is untouched via a privileged read.
    with da.get_conn() as conn:
        rows = conn.execute(
            "select id, value from rotation_thresholds where threshold_type='ratio_pivot_reference'"
        ).fetchall()
    assert rows, "seed missing ratio_pivot_reference"
    tid, before = rows[0]["id"], Decimal(rows[0]["value"])

    try:
        anon.table("rotation_thresholds").update({"value": 9.99}).eq("id", str(tid)).execute()
    except Exception:
        pass  # an error is also an acceptable denial

    with da.get_conn() as conn:
        after = Decimal(
            conn.execute(
                "select value from rotation_thresholds where id=%s", (tid,)
            ).fetchone()["value"]
        )
    assert after == before, "anon must not be able to mutate rotation_thresholds"
