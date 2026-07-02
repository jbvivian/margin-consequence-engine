-- 10_enable_rls.sql
-- Hardening (pre-Phase-5). Closes the Critical review finding: RLS was
-- disabled on every table, so the anon/publishable key — which a browser
-- frontend ships publicly — could READ AND WRITE all tables (mutate ledgers,
-- thresholds, snapshots; INSERT into append-only price_observations, which the
-- immutability trigger does not block).
--
-- Fix: enable RLS on every table and grant the anon role SELECT ONLY. No anon
-- write policy exists, so under RLS all anon INSERT/UPDATE/DELETE are denied.
-- The service_role (backend engine, snapshot_writer, ingestion) BYPASSES RLS,
-- and the direct psycopg connection runs as the table owner (also bypasses),
-- so no backend write path is affected. Broad anon READ is intentional: the
-- prototype's Signal Card / audit trail must show the full source→conversion→
-- assumption→confidence trace (guardrails §9, §11), so the UI reads structured
-- records, not just snapshots. Read-scoping can be tightened later; removing
-- anon WRITE is the security fix.

do $$
declare
    t text;
    tables text[] := array[
        'regions','crops','crop_years','rotation_systems','rotation_crop_members',
        'rotation_thresholds','enterprise_ledgers','enterprise_ledger_lines',
        'ledger_assumptions','drivers','driver_metadata','conversion_multipliers',
        'price_series','price_observations','price_derived_metrics','source_events',
        'event_driver_impacts','crop_driver_impact_vectors','consequence_maps',
        'crop_margin_snapshots','rotation_margin_snapshots','weekly_briefs',
        'source_audit_trail'
    ];
begin
    foreach t in array tables loop
        execute format('alter table %I enable row level security', t);
        execute format('drop policy if exists %I on %I', 'anon_read_' || t, t);
        execute format(
            'create policy %I on %I for select to anon using (true)',
            'anon_read_' || t, t
        );
    end loop;
end $$;
