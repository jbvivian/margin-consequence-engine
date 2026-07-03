"""P9-02..09 (DB): the weekly-brief pipeline against really-processed data,
with the LLM stubbed — API-independent, so it verifies everything EXCEPT the
live model call (that end-to-end run happens once, live, per the project's
verify-against-real-behavior discipline).

These tests never COMMIT a brief: store_brief is exercised inside a transaction
that is rolled back. weekly_briefs has a unique(rotation_id, week_start) and
store_brief deletes any existing brief for that key first — committing here
could clobber a real demo brief for the current week. Rolling back leaves the
DB exactly as found while still proving the write path end-to-end.

Requires migration 15 (weekly_briefs provenance columns) to be applied.
"""

from datetime import date
from decimal import Decimal

import pytest

pytest.importorskip("psycopg")
pytest.importorskip("anthropic")

from backend import data_access as da
from backend.enums import Direction, Unit
from backend.event_processor import process_event
from backend.rag.brief_contract import BriefOutput, brief_input_hash
from backend.rag.brief_generator import (
    BriefGenerationError,
    MAX_TOKENS,
    _fetch_crop_snapshot,
    _fetch_rotation_snapshot,
    _fetch_week_signal_rows,
    assemble_brief_input,
    generate_brief_prose,
    is_brief_stale,
    store_brief,
    week_start_for,
)
from backend.rag.brief_prompt import BRIEF_PROMPT_VERSION, SYSTEM_PROMPT
from backend.tests.conftest import load_fixture

pytestmark = pytest.mark.db

STUB_OUTPUT = BriefOutput(
    executive_summary="Soybeans remain favored across the rotation this week.",
    corn_section="Corn return is negative and a nitrogen shock adds High-urgency cost pressure.",
    soy_section="Soybeans carry no nitrogen line, so the shock leaves them neutral.",
    rotation_section="The comparison leans further toward soybeans.",
    countervailing_section="Fall prepay coverage remains an open question.",
    watch_next_section="Watch retail anhydrous quotes over the coming weeks.",
)


class _StubResponse:
    def __init__(self, parsed, stop_reason="end_turn"):
        self.stop_reason = stop_reason
        self.parsed_output = parsed


class _StubMessages:
    def __init__(self, response=None, raises=None):
        self._response = response
        self._raises = raises
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises is not None:
            raise self._raises
        return self._response


class _StubClient:
    def __init__(self, response=None, raises=None):
        self.messages = _StubMessages(
            response if (response is not None or raises is not None) else _StubResponse(STUB_OUTPUT),
            raises=raises,
        )


def _process_nitrogen_shock():
    fx = load_fixture("nitrogen_shock")
    sig = fx["signal"]
    with da.get_conn() as conn:
        event = da.fetch_event_by_headline(conn, fx["seeded_event_headline_prefix"])
    result = process_event(
        event.id,
        magnitude=Decimal(sig["magnitude"]),
        magnitude_unit=Unit(sig["unit"]),
        signal_direction=Direction(sig["direction"]),
        reprocess_seed=True,
        crop_scope=fx.get("crop_scope"),
    )
    return event, result


def _rotation_and_year():
    """The single seeded rotation + its crop year, read off a live snapshot."""
    with da.get_conn() as conn:
        row = conn.execute(
            "select rotation_id, crop_year_id from rotation_margin_snapshots "
            "order by snapshot_date desc limit 1"
        ).fetchone()
    if row is None:  # pragma: no cover — the engine keeps a current snapshot
        pytest.skip("no rotation snapshot exists — run the engine before this test")
    return row["rotation_id"], row["crop_year_id"]


def test_assemble_reflects_snapshots_and_the_weeks_signals(clean_processing):
    _process_nitrogen_shock()
    rotation_id, crop_year_id = _rotation_and_year()
    ws = week_start_for(date.today())

    with da.get_conn() as conn:
        bi = assemble_brief_input(conn, rotation_id, crop_year_id, ws)
        rot = _fetch_rotation_snapshot(conn, rotation_id, crop_year_id, date.today())

    # rotation posture restated verbatim from the snapshot — never recomputed
    assert bi.rotation_posture.rotation_posture == rot["rotation_posture"]
    assert bi.rotation_posture.raw_return_spread == (
        None if rot["raw_return_spread"] is None else str(rot["raw_return_spread"])
    )
    assert bi.corn is not None and bi.soy is not None

    # the week's nitrogen signals are present, corn ranked above soy
    corn_sig = next(s for s in bi.top_signals if s.crop == "CORN")
    soy_sig = next(s for s in bi.top_signals if s.crop == "SOY")
    assert corn_sig.severity == "High"
    assert corn_sig.normalized_impact_usd_per_acre == "21.95"  # traces to the fixture's gate figure
    assert bi.top_signals.index(corn_sig) < bi.top_signals.index(soy_sig)

    # every figure in the input is a restated fact, and the caveats are honest
    assert bi.confidence_label in {c for c in _distinct_snapshot_confidences(rotation_id, crop_year_id)}
    assert all(c.state in ("unevaluated", "supports", "refutes") for c in bi.countervailing)


def _distinct_snapshot_confidences(rotation_id, crop_year_id):
    with da.get_conn() as conn:
        rows = conn.execute(
            "select distinct confidence from crop_margin_snapshots where crop_year_id=%s",
            (crop_year_id,),
        ).fetchall()
    return {r["confidence"] for r in rows}


def test_store_writes_brief_and_audit_trail_then_rolls_back(clean_processing):
    event, _ = _process_nitrogen_shock()
    rotation_id, crop_year_id = _rotation_and_year()
    ws = week_start_for(date.today())
    stub = _StubClient()

    with da.get_conn() as conn:
        bi = assemble_brief_input(conn, rotation_id, crop_year_id, ws)
        rows = _fetch_week_signal_rows(conn, ws, date.today())
        corn = da.fetch_crop(conn, "CORN")
        soy = da.fetch_crop(conn, "SOY")
        corn_snap = _fetch_crop_snapshot(conn, corn.id, crop_year_id, date.today())
        soy_snap = _fetch_crop_snapshot(conn, soy.id, crop_year_id, date.today())
        rot_snap = _fetch_rotation_snapshot(conn, rotation_id, crop_year_id, date.today())

        out = generate_brief_prose(bi, client=stub, model="stub-model")
        brief = store_brief(
            conn, rotation_id, crop_year_id, ws, bi, out,
            rows, corn_snap, soy_snap, rot_snap, model_id="stub-model",
        )

        # the LLM prose landed in the right columns...
        assert brief.executive_summary == STUB_OUTPUT.executive_summary
        assert brief.corn_section == STUB_OUTPUT.corn_section
        # ...provenance is recorded, and the hash matches a fresh assembly
        assert brief.model_id == "stub-model"
        assert brief.prompt_version == BRIEF_PROMPT_VERSION
        assert brief.input_hash == brief_input_hash(bi)
        assert is_brief_stale(conn, brief.id) is False

        # top_signals is DETERMINISTIC (Python-formatted), not model output
        assert isinstance(brief.top_signals, list)
        assert any("Anhydrous ammonia jumps" in s for s in brief.top_signals)
        assert brief.confidence.value == bi.confidence_label

        # the call actually carried the contract
        call = stub.messages.calls[0]
        assert call["system"] == SYSTEM_PROMPT
        assert call["output_format"] is BriefOutput
        assert str(rotation_id) in call["messages"][0]["content"]

        # audit trail: deterministic snapshots, the real event, and the LLM call
        audit = conn.execute(
            "select source_type, event_id, snapshot_id, used_for, confidence "
            "from source_audit_trail where brief_id=%s",
            (brief.id,),
        ).fetchall()
        types = {a["source_type"] for a in audit}
        assert {"assumption", "event", "llm_explanation"} <= types
        # the real external event rides through with its source confidence
        event_rows = [a for a in audit if a["source_type"] == "event"]
        assert any(a["event_id"] == event.id for a in event_rows)

        conn.rollback()  # never persist a brief for the real current week

    # prove the rollback held: the exact row we stored is gone. (Assert on this
    # brief's id, not a count for the week — a separately-generated demo brief
    # for the current week is unrelated and must not fail this test.)
    with da.get_conn() as conn:
        persisted = conn.execute(
            "select 1 from weekly_briefs where id=%s", (brief.id,)
        ).fetchone()
    assert persisted is None


def test_refusal_and_validation_failure_store_nothing(clean_processing):
    _process_nitrogen_shock()
    rotation_id, crop_year_id = _rotation_and_year()
    ws = week_start_for(date.today())
    with da.get_conn() as conn:
        bi = assemble_brief_input(conn, rotation_id, crop_year_id, ws)

    # (a) structured refusal -> parsed_output=None, stop_reason='refusal'
    with pytest.raises(BriefGenerationError, match="declined"):
        generate_brief_prose(bi, client=_StubClient(_StubResponse(None, stop_reason="refusal")))
    # (b) empty-content stop -> parsed_output=None
    with pytest.raises(BriefGenerationError, match="no brief content"):
        generate_brief_prose(bi, client=_StubClient(_StubResponse(None, stop_reason="end_turn")))
    # (c) the real SDK path: non-conforming/truncated text makes parse() raise
    #     pydantic.ValidationError INSIDE the call; the layer converts it and
    #     names truncation (the usual cause) + the token cap.
    from pydantic import ValidationError as PydValidationError

    with pytest.raises(PydValidationError) as caught:
        BriefOutput.model_validate({"executive_summary": "only one field"})
    with pytest.raises(BriefGenerationError, match=f"MAX_TOKENS \\({MAX_TOKENS}\\)"):
        generate_brief_prose(bi, client=_StubClient(raises=caught.value))
