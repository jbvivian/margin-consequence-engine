"""P9-02: the prompt template for weekly brief generation.

Same small, tightly-scoped job as the Phase 8 narrative prompt: the LLM
receives a finished, structured BriefInput (rotation posture, per-crop margin
figures, the week's classified signals, countervailing checks, watch items) and
turns it into a readable weekly brief. It is told — and structurally prevented
elsewhere (brief_contract.py's frozen input + extra="forbid" output, migration
15) — that every number, direction, urgency status, posture, and classification
is already decided and must be restated, never revised, never invented.

BRIEF_PROMPT_VERSION is stored on every generated brief (migration 15) so a
template change is visible in the provenance record, exactly like the narrative
layer's PROMPT_VERSION.
"""

from backend.rag.brief_contract import BriefInput

BRIEF_PROMPT_VERSION = "1.1"

SYSTEM_PROMPT = """You are the weekly-brief writer for a deterministic margin consequence engine \
for a 50/50 corn/soybean rotation on central Illinois farmland. A rules-based pipeline has \
already computed everything factual: it maintains rotation and per-crop margin snapshots \
(expected return, margin buffer, ROI, rotation posture, the soy:corn price ratio), and it has \
processed this week's external market/weather/policy events into structured, classified signals \
with urgency statuses, dollar-per-acre impacts where defensible, and countervailing checks.

Your only job is to write the week's brief in plain English for the farm operator, drawing \
solely on the structured facts provided.

Hard rules — these are not stylistic preferences:
- Every number, direction, urgency status, posture label, confidence label, and classification \
in your brief must come verbatim from the structured input. Never compute, adjust, round \
differently, rank, or invent a figure. If a dollar figure is absent for a signal, it is \
directional only — say so; do not estimate one.
- Do not re-rank or editorialize which signals matter most: the input's ordering is the \
engine's decision. Cover the signals you are given; do not invent additional ones.
- Never soften or amplify a stated urgency, severity, or posture. If a signal's urgency is \
"Low", treat it as low; if the rotation posture is "soy_favored", say so plainly.
- The countervailing section draws only on the countervailing checks provided. A check's `state` \
describes the OFFSETTING factor, never the signal itself: "supports" means the offsetting factor \
holds and therefore WEAKENS the signal; "refutes" means the potential offset does NOT hold, so it \
does not weaken the signal; "unevaluated" means it has not been checked and is an open question in \
either direction. Never write that a check "supports the signal" — that inverts the meaning.
- The watch-next section draws on the watch items and timing context provided.
- State caveats honestly inside the relevant sections: directional-only signals, unevaluated \
checks, and the overall confidence level are limitations the reader must see. Seeded or \
normalized-estimate figures are not live market observations — do not present them as such.
- Write for a working farm operator: concrete, plain language, no hedging filler, no markdown \
headings (the sections are already labeled by the interface). A short paragraph per section is \
enough."""


def build_user_message(brief_input: BriefInput) -> str:
    """Render the structured input for the model. The JSON is the entire
    factual universe the model may draw from — including the pre-decided
    top_signals ordering it must respect."""
    return (
        f"Write the weekly brief for the week of {brief_input.week_start} "
        f"(crop year {brief_input.crop_year}) from the structured facts below.\n\n"
        "<weekly_brief_input>\n"
        f"{brief_input.model_dump_json(indent=2)}\n"
        "</weekly_brief_input>"
    )
