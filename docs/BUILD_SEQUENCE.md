# Build Sequence

This is the operational build order Claude Code follows. It is the canonical sequence — if any other document's ordering disagrees with this one, this file wins.

## The sequence

| Step | Phase | Name | Goal | Definition of done |
|---|---|---|---|---|
| 1 | 0 | Architecture Guardrails | Stop Claude Code from inventing the product | Project rules written; every Claude Code prompt references guardrails; test scenarios explicit |
| 2 | 1 | Database Foundation | Build the database spine before app logic | Full schema exists; corn/soy ledgers seeded; rotation system exists; driver metadata exists; snapshot tables ready |
| 3 | 2 | Pydantic Schemas | Mirror database logic in strict Python models | Python models enforce the same logic as the DB; bad/missing fields fail validation; no LLM involvement yet |
| 4 | 3 | Deterministic Engine | Make the math work locally before ingestion/UI | Engine produces crop/rotation snapshots; crops compared by return/acre, ROI, and margin buffer, with a subordinate soy:corn price-ratio reference and divergence flag; urgency is deterministic; no LLM |
| 5 | 4 | Unit & Scenario Tests | Prevent Claude Code from breaking logic later | Core tests pass locally; each scenario in `TEST_SCENARIOS.md` produces expected behavior; shared events processed once then split |
| 6 | 5 | Minimal UI | Display deterministic snapshots before narrative | Frontend reads snapshots from the database; no margin math in the browser; dashboard shows corn, soy, spread, ROI, pivot, status, and price-ratio reference |
| 7 | 6 | First Ingestion Workers | Replace seeded data with real/semi-real observations | Raw observations stored; derived metrics stored separately; Margin Map uses smoothed prices; Signal Cards reference spot moves |
| 8 | 7 | Shared Event Processing | Add external events without duplicating narratives | One event creates divergent crop impacts; no double-counting; every signal has auditability |
| 9 | 8 | Narrative & RAG Layer | Add explanation after the deterministic system works | LLM only explains structured facts; urgency remains deterministic; explanations include caveats and verification metrics |
| 10 | 9 | Weekly Brief | Generate a useful buyer-facing artifact | Brief generated from structured data, not raw articles; explains rotation posture; source-backed and caveated |
| 11 | 10 | Demo Hardening | Make the prototype credible enough to show | App demos end to end; logic is explainable; clear audit trail; clear delineation of real vs. seeded data |

**Hard rules, independent of phase:**
- Do not build the LLM narrative layer before the deterministic engine works.
- Do not build the frontend before the snapshot layer exists.
- Do not add large-scale ingestion before seeded scenarios pass.

## Reconciling this with the snapshot writer

`ARCHITECTURE_GUARDRAILS.md` section 12 lists "snapshot writer" as its own step between the deterministic engine and the minimal UI. In this phase-numbered sequence, the snapshot writer is not a standalone phase — it's part of Phase 3's deliverable, since "engine produces crop/rotation snapshots" is explicitly in Phase 3's definition of done. Phase 5 (Minimal UI) then reads from snapshots that already exist. This is a deliberate fold, not an omission.

## Why this differs from the conceptual sequence in PROJECT_OVERVIEW

`Project_Overview` describes an idealized conceptual order: schema → ontology → enterprise ledger → **ingestion** → validation → deterministic rules → consequence classification → evidence records → tests → user-facing explanation → RAG narrative. Note that ingestion appears early there — fourth, before the deterministic rules even exist.

The operational sequence above deliberately delays real ingestion to Phase 6, **after** the deterministic engine (Phase 3) and the test suite (Phase 4) are proven against seeded fixture data, and even after the minimal UI (Phase 5). This isn't a contradiction — it's risk management. The conceptual sequence describes the dependency graph of ideas (you can't have an ingestion concept without a schema and an ontology to ingest into). The operational sequence describes the order in which to actually write and prove code, and the guiding rule there is explicit: don't connect real, messy, live data sources until the math has already been proven correct on data you control. Build on fixtures first; only then go live.

If these two ever seem to disagree on something other than ingestion timing, treat it as a signal to re-read both documents rather than pick one arbitrarily — that kind of disagreement is exactly what this file exists to catch.
