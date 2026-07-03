"""Phase 8 — Narrative & RAG layer.

The FIRST place in this codebase an LLM appears. Everything upstream
(engine, event processing, consequence maps) is deterministic and finished
before anything here runs (Guardrail 2.10). This package only narrates:
it reads structured consequence maps and writes plain-English explanations
to the separate narrative_explanations table (migration 14) — a table with
no columns for urgency, materiality, direction, or dollars, so generated
text structurally cannot land where deterministic values live (Guardrail
2.11).
"""
