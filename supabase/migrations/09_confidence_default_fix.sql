-- 09_confidence_default_fix.sql
-- Phase 2 — Pydantic Schemas (mirror-check catch)
-- Column defaults used the shorthand 'Seeded' instead of the canonical
-- confidence label from ARCHITECTURE_GUARDRAILS.md §9 ('Seeded demo data').
-- Building the strict Pydantic ConfidenceLevel enum (Phase 2) surfaced the
-- drift. Defaults only — does not touch existing rows.

alter table enterprise_ledgers    alter column confidence set default 'Seeded demo data';
alter table ledger_assumptions    alter column confidence set default 'Seeded demo data';
alter table crop_margin_snapshots alter column confidence set default 'Seeded demo data';
alter table weekly_briefs         alter column confidence set default 'Seeded demo data';
