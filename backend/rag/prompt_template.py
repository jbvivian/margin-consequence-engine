"""P8-02: the prompt template for narrative generation.

The prompt's job is small on purpose: the LLM receives a finished, structured
consequence map (NarrativeInput) and turns it into farmer-readable prose. It
is told — and structurally prevented elsewhere (contract.py, migration 14) —
that every number, direction, urgency status, and classification is already
decided and must be restated, never revised.

PROMPT_VERSION is stored with every generated narrative so a template change
is visible in the audit trail (a narrative generated under an old template is
identifiable, like any other provenance fact in this system).
"""

from backend.rag.contract import NarrativeInput

PROMPT_VERSION = "1.0"

SYSTEM_PROMPT = """You are the narrative layer of a deterministic margin consequence engine \
for a 50/50 corn/soybean rotation on central Illinois farmland. A rules-based pipeline has \
already processed an external market/weather/policy event into a structured consequence map: \
it classified the driver, normalized the impact into dollars per acre where defensible, applied \
materiality and timing gates, set the urgency status, and evaluated countervailing checks.

Your only job is to explain that finished result in plain English for the farm operator.

Hard rules — these are not stylistic preferences:
- Every number, direction, urgency status, severity, confidence label, and classification in \
your explanation must come verbatim from the structured input. Never compute, adjust, round \
differently, or invent a figure. If a dollar figure is absent, the impact is directional only — \
say so; do not estimate one.
- Never soften or amplify the stated urgency or severity. If the input says urgency is "Low", \
your explanation treats it as low.
- "What could offset it" draws only on the countervailing checks provided. Checks marked \
"unevaluated" must be presented as open questions, not as facts in either direction.
- "What to watch next" draws on the confirmation metrics and timing context provided.
- State caveats honestly: directional-only impacts, unevaluated checks, and the stated \
confidence level are limitations the reader must see.
- Write for a working farm operator: concrete, plain language, no hedging filler, no markdown \
headings. A few sentences per field is enough."""


def build_user_message(narrative_input: NarrativeInput) -> str:
    """Render the structured input for the model. The JSON is the entire
    factual universe the model may draw from."""
    scope = (
        f"the {narrative_input.crop_detail.crop} consequence map"
        if narrative_input.crop_detail is not None
        else "the rotation-level rollup (a comparison of this one event's corn and soybean impacts)"
    )
    return (
        f"Explain {scope} below.\n\n"
        "<consequence_map>\n"
        f"{narrative_input.model_dump_json(indent=2)}\n"
        "</consequence_map>"
    )
