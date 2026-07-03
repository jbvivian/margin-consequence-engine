-- 15_weekly_brief_provenance.sql
-- Phase 9 — Weekly Brief generator
--
-- weekly_briefs predates the LLM layer (created in migration 07, Phase 1). The
-- Phase 8 narrative layer established provenance columns on its output table
-- (migration 14: narrative_explanations.model_id / prompt_version /
-- input_hash). The weekly brief is the SECOND — and only other — LLM output in
-- the system, so it carries the SAME provenance triple, for the same reasons:
--   * model_id      — which model wrote the prose (explicit, never "latest").
--   * prompt_version — which template version, so a template change is visible.
--   * input_hash    — sha256 of the frozen BriefInput the prose was generated
--                     from; if the underlying deterministic facts change, the
--                     brief is stale and must be regenerated (replace, never
--                     edit — same discipline as narrative_explanations and the
--                     append-only observation rule).
--
-- All three are nullable: a brief may exist as a purely deterministic
-- structured record (top_signals + confidence) before any prose is generated,
-- exactly as the frontend already renders it (WeeklyBrief.tsx shows "Not yet
-- generated" per empty section). RLS is unchanged — weekly_briefs already has
-- the anon SELECT-only policy from migration 10; adding columns does not touch
-- policies.

alter table weekly_briefs
    add column model_id       text,
    add column prompt_version text,
    add column input_hash     text;

comment on column weekly_briefs.model_id is 'LLM that generated the prose sections (explicit model id, e.g. claude-opus-4-8). Null until prose is generated.';
comment on column weekly_briefs.prompt_version is 'brief_prompt.py BRIEF_PROMPT_VERSION under which the prose was generated. Null until prose is generated.';
comment on column weekly_briefs.input_hash is 'sha256 of the frozen BriefInput the prose explains. Regeneration signal: a differing fresh hash means the deterministic facts moved and the brief is stale.';
