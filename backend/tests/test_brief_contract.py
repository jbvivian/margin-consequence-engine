"""P9-01 (pure): the brief input/output contract and the deterministic
ranking/labeling that happens BEFORE the LLM — the Guardrail 2.11 boundary and
the "deterministic before articulate" thesis, held as a matter of types and
pure functions, no DB or API."""

import pytest
from pydantic import ValidationError

from backend.enums import ConfidenceLevel
from backend.rag.brief_contract import (
    BriefInput,
    BriefOutput,
    CountervailingFacts,
    CropMarginFacts,
    RotationPostureFacts,
    SignalFacts,
    WatchItem,
    brief_input_hash,
)
from backend.rag.brief_generator import (
    _overall_confidence,
    _rank_key,
    format_top_signals,
)
from backend.rag.brief_prompt import SYSTEM_PROMPT, build_user_message

BRIEF_FIELDS = dict(
    executive_summary="Soybeans are favored this week.",
    corn_section="Corn return is negative on a nitrogen shock.",
    soy_section="Soybeans carry no nitrogen line.",
    rotation_section="The comparison leans toward soy.",
    countervailing_section="Fall prepay coverage is an open question.",
    watch_next_section="Watch retail anhydrous quotes.",
)


def _signal(**overrides):
    base = dict(
        consequence_map_id="00000000-0000-0000-0000-000000000001",
        crop="CORN",
        headline="Anhydrous ammonia jumps $200/ton",
        driver_name="fertilizer",
        consequence_type="input_cost_pressure",
        direction="down",
        severity="High",
        confidence="Normalized estimate",
        normalized_impact_usd_per_acre="21.95",
        is_directional_only=False,
        recommended_action="Review immediately.",
        event_date="2026-03-10",
        source_url=None,
    )
    base.update(overrides)
    return SignalFacts(**base)


def _brief_input(**overrides):
    base = dict(
        rotation_id="00000000-0000-0000-0000-0000000000aa",
        crop_year=2026,
        week_start="2026-06-29",
        rotation_posture=RotationPostureFacts(
            snapshot_date="2026-07-02",
            rotation_posture="soy_favored",
            risk_adjusted_rotation_posture="soy_favored (3-0)",
            raw_return_spread="-193.47",
        ),
        corn=CropMarginFacts(crop="CORN", snapshot_date="2026-07-02", confidence="Normalized estimate"),
        soy=CropMarginFacts(crop="SOY", snapshot_date="2026-07-02", confidence="Normalized estimate"),
        top_signals=[_signal()],
        countervailing=[
            CountervailingFacts(
                signal_headline="Anhydrous ammonia jumps $200/ton",
                description="fall prepay coverage",
                state="unevaluated",
            )
        ],
        watch_items=[WatchItem(signal_headline="Anhydrous ammonia jumps $200/ton", metric="retail quotes")],
        confidence_label="Normalized estimate",
    )
    base.update(overrides)
    return BriefInput(**base)


# --- BriefOutput: the structural guarantee ----------------------------------

def test_output_is_prose_only_extra_fields_rejected():
    # A response that tries to smuggle a deterministic value (a posture, a
    # dollar figure, its own ranked signals) alongside the prose fails outright.
    for forbidden in ("rotation_posture", "top_signals", "raw_return_spread", "confidence"):
        with pytest.raises(ValidationError):
            BriefOutput(**BRIEF_FIELDS, **{forbidden: "soy_favored"})


def test_output_requires_all_six_sections():
    for missing in BRIEF_FIELDS:
        partial = {k: v for k, v in BRIEF_FIELDS.items() if k != missing}
        with pytest.raises(ValidationError):
            BriefOutput(**partial)


def test_output_has_no_nonstring_fields():
    assert all(f.annotation is str for f in BriefOutput.model_fields.values()), (
        "BriefOutput must contain only str prose fields (Guardrail 2.11) — "
        "top_signals and confidence are deterministic, not LLM output"
    )


# --- BriefInput --------------------------------------------------------------

def test_input_is_frozen():
    bi = _brief_input()
    with pytest.raises(ValidationError):
        bi.confidence_label = "High confidence"
    with pytest.raises(ValidationError):
        bi.rotation_posture.rotation_posture = "corn_favored"


def test_hash_changes_when_any_deterministic_fact_changes():
    base = brief_input_hash(_brief_input())
    assert brief_input_hash(_brief_input()) == base  # stable
    assert brief_input_hash(_brief_input(confidence_label="Seeded demo data")) != base
    assert brief_input_hash(_brief_input(top_signals=[_signal(severity="Medium")])) != base


# --- deterministic ranking / labeling (the "before articulate" half) --------

def test_rank_orders_by_urgency_then_numeric_then_size():
    high = _signal(severity="High")
    medium = _signal(severity="Medium")
    low_numeric = _signal(severity="Low", normalized_impact_usd_per_acre="5.00", is_directional_only=False)
    low_directional = _signal(
        severity="Low", normalized_impact_usd_per_acre=None, is_directional_only=True
    )
    ranked = sorted([low_directional, medium, low_numeric, high], key=_rank_key, reverse=True)
    assert [s.severity for s in ranked] == ["High", "Medium", "Low", "Low"]
    # at equal (Low) urgency, the numeric signal outranks the directional-only one
    assert ranked[2] is low_numeric and ranked[3] is low_directional


def test_overall_confidence_is_the_most_caveated_input():
    # the brief is only as trustworthy as its weakest margin input
    assert _overall_confidence(
        [ConfidenceLevel.HIGH, ConfidenceLevel.SEEDED]
    ) is ConfidenceLevel.SEEDED
    assert _overall_confidence(
        [ConfidenceLevel.NORMALIZED_ESTIMATE, ConfidenceLevel.NORMALIZED_ESTIMATE]
    ) is ConfidenceLevel.NORMALIZED_ESTIMATE
    # no inputs at all -> the most honest default
    assert _overall_confidence([None, None]) is ConfidenceLevel.SEEDED


def test_format_top_signals_is_deterministic_and_figure_faithful():
    strings = format_top_signals([_signal(), _signal(crop=None, severity="Medium", normalized_impact_usd_per_acre=None, is_directional_only=True)])
    assert "Anhydrous ammonia jumps $200/ton" in strings[0]
    assert "$21.95/acre" in strings[0] and "High urgency" in strings[0]
    # rotation-level directional signal renders its scope + honest caveat
    assert "rotation:" in strings[1] and "directional only" in strings[1]


# --- prompt template ---------------------------------------------------------

def test_user_message_carries_the_deterministic_facts_verbatim():
    msg = build_user_message(_brief_input())
    for fact in ("21.95", "soy_favored", "-193.47", "fall prepay coverage"):
        assert fact in msg


def test_system_prompt_states_the_hard_rules():
    for phrase in ("Never compute", "directional only", "unevaluated", "re-rank"):
        assert phrase in SYSTEM_PROMPT
