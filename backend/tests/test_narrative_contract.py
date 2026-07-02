"""P8-01/P8-06 (pure): the LLM input/output contract enforces Guardrail 2.11
without any DB or API — the boundary must hold as a matter of types."""

import pytest
from pydantic import ValidationError

from backend.rag.contract import (
    CountervailingCheckInput,
    CropImpactDetail,
    DeterministicClassification,
    EventContext,
    NarrativeInput,
    NarrativeOutput,
    RotationRollupDetail,
    TimingContext,
    input_hash,
)
from backend.rag.prompt_template import SYSTEM_PROMPT, build_user_message

NARRATIVE_FIELDS = dict(
    explanation="Anhydrous ammonia rose $150/ton.",
    why_it_matters="Corn nitrogen cost rises about $18.60/acre.",
    what_could_offset_it="Fall prepay coverage is an open question.",
    what_to_watch_next="Retail quotes and natural gas trends.",
    confidence_caveats="Normalized estimate; two checks unevaluated.",
)


def _crop_detail(**overrides):
    base = dict(
        crop="CORN",
        signal_direction="up",
        magnitude="150",
        magnitude_unit="USD_PER_TON",
        margin_direction="down",
        normalized_impact_usd_per_acre="-18.60",
        is_directional_only=False,
        normalization_reason="conversion applied",
        urgency_reasons=["exceeds materiality threshold"],
    )
    base.update(overrides)
    return CropImpactDetail(**base)


def _narrative_input(**overrides):
    base = dict(
        consequence_map_id="00000000-0000-0000-0000-000000000001",
        event=EventContext(
            headline="Anhydrous ammonia +$150/ton",
            event_date="2026-03-01",
            event_type="fertilizer_shock",
            confidence="Manual input",
        ),
        driver_name="fertilizer",
        driver_category="input_cost",
        classification=DeterministicClassification(
            consequence_type="input_cost_pressure",
            direction="down",
            severity="High",
            confidence="Normalized estimate",
            recommended_action="Review immediately — exceeds the seeded materiality threshold.",
        ),
        crop_detail=_crop_detail(),
        rotation_detail=None,
        timing=TimingContext(impact_realization_lag_days=30),
        countervailing_checks=[
            CountervailingCheckInput(description="fall prepay coverage", state="unevaluated")
        ],
        confirmation_metrics=["retail anhydrous quotes"],
        conversion_multiplier_id=None,
    )
    base.update(overrides)
    return NarrativeInput(**base)


# --- NarrativeOutput: the structural guarantee ------------------------------

def test_output_is_prose_only_extra_fields_rejected():
    # A response that tries to smuggle a deterministic field alongside the
    # prose fails validation outright — this is the P8-06 mechanism.
    for forbidden in ("urgency", "severity", "normalized_impact_usd_per_acre", "direction"):
        with pytest.raises(ValidationError):
            NarrativeOutput(**NARRATIVE_FIELDS, **{forbidden: "High"})


def test_output_requires_all_five_fields():
    for missing in NARRATIVE_FIELDS:
        partial = {k: v for k, v in NARRATIVE_FIELDS.items() if k != missing}
        with pytest.raises(ValidationError):
            NarrativeOutput(**partial)


def test_output_has_no_nonstring_fields():
    # Every field the model can emit is prose. If a numeric or enum field is
    # ever added here, this test forces a deliberate conversation about it.
    assert all(
        f.annotation is str for f in NarrativeOutput.model_fields.values()
    ), "NarrativeOutput must contain only str fields (Guardrail 2.11)"


# --- NarrativeInput ----------------------------------------------------------

def test_input_requires_exactly_one_detail():
    rotation = RotationRollupDetail(
        rotation_effect="toward_soy",
        corn_direction="down", corn_urgency="High",
        soy_direction="neutral", soy_urgency="Low",
    )
    with pytest.raises(ValidationError):
        _narrative_input(crop_detail=None, rotation_detail=None)
    with pytest.raises(ValidationError):
        _narrative_input(rotation_detail=rotation)  # both set
    assert _narrative_input(crop_detail=None, rotation_detail=rotation).rotation_detail is rotation


def test_input_is_frozen():
    ni = _narrative_input()
    with pytest.raises(ValidationError):
        ni.driver_name = "something_else"
    with pytest.raises(ValidationError):
        ni.classification.severity = "Low"


# --- input_hash ---------------------------------------------------------------

def test_hash_stable_for_identical_inputs():
    assert input_hash(_narrative_input()) == input_hash(_narrative_input())


def test_hash_changes_when_any_deterministic_fact_changes():
    base = input_hash(_narrative_input())
    changed_severity = _narrative_input(
        classification=DeterministicClassification(
            consequence_type="input_cost_pressure",
            direction="down",
            severity="Medium",  # <- only change
            confidence="Normalized estimate",
            recommended_action="Review immediately — exceeds the seeded materiality threshold.",
        )
    )
    changed_dollars = _narrative_input(
        crop_detail=_crop_detail(normalized_impact_usd_per_acre="-19.00")
    )
    assert input_hash(changed_severity) != base
    assert input_hash(changed_dollars) != base


# --- prompt template -----------------------------------------------------------

def test_user_message_carries_the_deterministic_facts_verbatim():
    msg = build_user_message(_narrative_input())
    for fact in ("-18.60", "High", "input_cost_pressure", "fall prepay coverage"):
        assert fact in msg


def test_system_prompt_states_the_hard_rules():
    for phrase in ("Never compute", "directional only", "unevaluated"):
        assert phrase in SYSTEM_PROMPT
