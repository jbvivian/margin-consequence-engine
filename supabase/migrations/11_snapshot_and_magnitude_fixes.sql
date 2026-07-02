-- 11_snapshot_and_magnitude_fixes.sql
-- Hardening (pre-Phase-5).
--
-- M9: rotation_margin_snapshots.rotation_materiality_delta was being populated
-- with the margin-buffer spread — a name/content mismatch. Add an explicit
-- margin_buffer_spread column for that value; rotation_materiality_delta is now
-- reserved for a genuine event-driven materiality delta (written NULL until a
-- later phase computes it) so the column name never lies about its contents.
--
-- H2 (defense in depth): event_driver_impacts.magnitude is an unsigned SIZE;
-- direction carries the sign. A signed-negative magnitude with direction=down
-- double-negates downstream. The application layer now rejects negative
-- magnitudes; this CHECK enforces the same invariant at the database.

alter table rotation_margin_snapshots
    add column margin_buffer_spread numeric;

comment on column rotation_margin_snapshots.margin_buffer_spread is
'Corn margin buffer minus soy margin buffer (a rotation comparison input). Distinct from rotation_materiality_delta.';

comment on column rotation_margin_snapshots.rotation_materiality_delta is
'Reserved for an event-driven materiality delta; NULL until a later phase computes it. NOT the margin-buffer spread (see margin_buffer_spread).';

alter table event_driver_impacts
    add constraint chk_magnitude_nonneg check (magnitude is null or magnitude >= 0);
