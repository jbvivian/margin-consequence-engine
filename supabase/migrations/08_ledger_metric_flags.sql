-- 08_ledger_metric_flags.sql
-- Phase 1 — Database Foundation (follow-up to 02_ledger_schema.sql)
-- Adds include_in_metrics to ledger lines.
--
-- Why: some ledger lines are real money that must reconcile to published
-- budgets (farmdoc gross revenue) but are NOT part of the deterministic
-- metric definitions. Expected Revenue Per Acre is locked as
-- yield x smoothed price (ARCHITECTURE_GUARDRAILS.md, Ledger Math) — so
-- government commodity payments (ARC/PLC) and crop insurance proceeds are
-- carried as lines flagged include_in_metrics = false. They appear in audit
-- trails and reconciliation checks, never in Expected Revenue / Expected
-- Return calculations.

alter table enterprise_ledger_lines
    add column include_in_metrics boolean not null default true;

comment on column enterprise_ledger_lines.include_in_metrics is
'False = line is kept for reconciliation/audit against the source budget (e.g., ARC/PLC government payments, crop insurance proceeds) but is excluded from deterministic metric calculations. Expected Revenue Per Acre = yield x smoothed price only.';
