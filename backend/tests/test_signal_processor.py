"""P8-03..07 (DB): the narrative pipeline against a really-processed event,
with the LLM stubbed — API-independent, so it verifies everything EXCEPT the
live model call (that end-to-end run happens once the key exists, per the
project's verify-against-real-behavior discipline).

Requires migration 14 (narrative_explanations) to be applied.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

pytest.importorskip("psycopg")
pytest.importorskip("anthropic")

from backend import data_access as da
from backend.enums import Direction, Unit
from backend.event_processor import process_event
from backend.rag.contract import NarrativeOutput, input_hash
from backend.rag.prompt_template import PROMPT_VERSION, SYSTEM_PROMPT
from backend.rag.signal_processor import (
    NarrativeGenerationError,
    assemble_input,
    generate_narrative,
    is_stale,
    narrate_consequence_map,
    narrate_event,
)
from backend.tests.conftest import load_fixture

pytestmark = pytest.mark.db

STUB_OUTPUT = NarrativeOutput(
    explanation="Anhydrous ammonia moved up sharply.",
    why_it_matters="Corn carries the nitrogen line; soybeans do not.",
    what_could_offset_it="Fall prepay coverage remains an open question.",
    what_to_watch_next="Retail quotes over the coming weeks.",
    confidence_caveats="Normalized estimate; some checks unevaluated.",
)


class _StubResponse:
    def __init__(self, parsed, stop_reason="end_turn"):
        self.stop_reason = stop_reason
        self.parsed_output = parsed


class _StubMessages:
    def __init__(self, response=None, raises=None):
        # `raises` models the REAL SDK: messages.parse() validates the response
        # text inside the call, so truncated/non-conforming output surfaces as
        # a raised pydantic.ValidationError, not a returned parsed_output=None.
        self._response = response
        self._raises = raises
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises is not None:
            raise self._raises
        return self._response


class _StubClient:
    """Quacks like anthropic.Anthropic for the one method the processor uses."""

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


def _map_by_crop(result, crop_code):
    corn_id = next(s.vector.crop_id for s in result.crop_summaries if s.crop_code == crop_code)
    return next(m for m in result.consequence_maps if m.crop_id == corn_id)


def test_assemble_input_mirrors_the_persisted_map(clean_processing):
    event, result = _process_nitrogen_shock()
    corn_map = _map_by_crop(result, "CORN")

    with da.get_conn() as conn:
        ni = assemble_input(conn, corn_map.id)

    assert ni.consequence_map_id == str(corn_map.id)
    assert ni.event.headline == event.headline
    assert ni.driver_name == "fertilizer"
    assert ni.classification.severity == corn_map.severity
    assert ni.classification.consequence_type == corn_map.consequence_type.value
    assert ni.crop_detail is not None and ni.rotation_detail is None
    assert ni.crop_detail.crop == "CORN"
    assert (
        ni.crop_detail.normalized_impact_usd_per_acre
        == corn_map.structured_output["impact"]["normalized_impact_usd_per_acre"]
    )
    # every seeded fertilizer check rides along, honestly stated
    assert len(ni.countervailing_checks) > 0
    assert all(c.state in ("unevaluated", "supports", "refutes") for c in ni.countervailing_checks)


def test_rollup_map_assembles_rotation_detail(clean_processing):
    _, result = _process_nitrogen_shock()
    rollup = next(m for m in result.consequence_maps if m.crop_id is None)
    with da.get_conn() as conn:
        ni = assemble_input(conn, rollup.id)
    assert ni.rotation_detail is not None and ni.crop_detail is None
    assert ni.rotation_detail.rotation_effect == rollup.structured_output["rotation_effect"]


def test_narrate_stores_prose_and_provenance(clean_processing):
    _, result = _process_nitrogen_shock()
    corn_map = _map_by_crop(result, "CORN")
    stub = _StubClient()

    record = narrate_consequence_map(corn_map.id, client=stub, model="stub-model")

    assert record.consequence_map_id == corn_map.id
    assert record.explanation == STUB_OUTPUT.explanation
    assert record.model_id == "stub-model"
    assert record.prompt_version == PROMPT_VERSION

    # the call actually carried the contract: system prompt + structured facts
    call = stub.messages.calls[0]
    assert call["system"] == SYSTEM_PROMPT
    assert str(corn_map.id) in call["messages"][0]["content"]
    assert call["output_format"] is NarrativeOutput

    # provenance hash matches a fresh assembly => not stale
    with da.get_conn() as conn:
        assert record.input_hash == input_hash(assemble_input(conn, corn_map.id))
        assert is_stale(conn, corn_map.id) is False


def test_renarration_replaces_never_accumulates(clean_processing):
    _, result = _process_nitrogen_shock()
    corn_map = _map_by_crop(result, "CORN")
    narrate_consequence_map(corn_map.id, client=_StubClient(), model="stub-model")
    narrate_consequence_map(corn_map.id, client=_StubClient(), model="stub-model-2")
    with da.get_conn() as conn:
        rows = conn.execute(
            "select model_id from narrative_explanations where consequence_map_id=%s",
            (corn_map.id,),
        ).fetchall()
    assert len(rows) == 1 and rows[0]["model_id"] == "stub-model-2"


def test_narrate_event_covers_all_three_maps(clean_processing):
    event, result = _process_nitrogen_shock()
    records = narrate_event(event.id, client=_StubClient(), model="stub-model")
    assert len(records) == 3
    assert {r.consequence_map_id for r in records} == {m.id for m in result.consequence_maps}


def test_reprocessing_cascades_narratives_away(clean_processing):
    event, result = _process_nitrogen_shock()
    narrate_event(event.id, client=_StubClient(), model="stub-model")
    # Guard against a vacuous pass: prove narratives actually existed before
    # reprocessing, or "count == 0 after" would hold trivially if narration
    # had silently stored nothing.
    with da.get_conn() as conn:
        before = conn.execute(
            "select count(*) from narrative_explanations n "
            "join consequence_maps m on m.id = n.consequence_map_id where m.event_id = %s",
            (event.id,),
        ).fetchone()["count"]
    assert before == 3
    # reprocess: consequence maps are deleted and rebuilt -> narratives must
    # cascade with the old maps, not orphan (the FK is the enforcement)
    _process_nitrogen_shock()
    with da.get_conn() as conn:
        count = conn.execute(
            """select count(*) from narrative_explanations n
               join consequence_maps m on m.id = n.consequence_map_id
               where m.event_id = %s""",
            (event.id,),
        ).fetchone()["count"]
        orphans = conn.execute(
            """select count(*) from narrative_explanations n
               where not exists (select 1 from consequence_maps m where m.id = n.consequence_map_id)""",
        ).fetchone()["count"]
    assert count == 0
    assert orphans == 0


def test_refusal_and_validation_failure_store_nothing(clean_processing):
    _, result = _process_nitrogen_shock()
    corn_map = _map_by_crop(result, "CORN")

    # (a) structured refusal with no text block -> parse() returns
    #     parsed_output=None, stop_reason='refusal'
    with pytest.raises(NarrativeGenerationError, match="declined"):
        narrate_consequence_map(
            corn_map.id, client=_StubClient(_StubResponse(None, stop_reason="refusal"))
        )
    # (b) empty-content stop with no text block -> parsed_output=None
    with pytest.raises(NarrativeGenerationError, match="no narratable content"):
        narrate_consequence_map(
            corn_map.id, client=_StubClient(_StubResponse(None, stop_reason="end_turn"))
        )
    # (c) THE REAL SDK PATH: truncated/non-conforming text makes
    #     messages.parse() raise pydantic.ValidationError from inside the call.
    #     The layer must convert that to NarrativeGenerationError, not let the
    #     raw pydantic error escape.
    real_error = None
    try:
        NarrativeOutput.model_validate_json('{"explanation": "only one field"}')
    except ValidationError as e:
        real_error = e
    assert real_error is not None, "expected a real pydantic ValidationError to reuse"
    with pytest.raises(NarrativeGenerationError, match="did not conform"):
        narrate_consequence_map(corn_map.id, client=_StubClient(raises=real_error))

    with da.get_conn() as conn:
        count = conn.execute(
            "select count(*) from narrative_explanations where consequence_map_id=%s",
            (corn_map.id,),
        ).fetchone()["count"]
    assert count == 0


def test_generate_requires_api_key_when_no_client_supplied(monkeypatch):
    # pure-ish guard: with no client and no key, the error is loud and named
    from backend import config
    from backend.tests.test_narrative_contract import _narrative_input

    monkeypatch.setattr(config.settings, "anthropic_api_key", None)

    with pytest.raises(NarrativeGenerationError, match="ANTHROPIC_API_KEY"):
        generate_narrative(_narrative_input())
