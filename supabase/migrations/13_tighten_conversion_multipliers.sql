-- 13_tighten_conversion_multipliers.sql
-- Hardening (pre-Phase-5). Review finding M7: the Rule of the Conversion Table
-- requires every conversion record to carry driver, crop, region, ledger line,
-- and crop year — but the columns were nullable, so the model contract was
-- looser than the architecture, and normalize_impact treated a NULL crop_year
-- as "not stale". All seeded records already populate these fields; make the
-- requirement explicit so a crop-specific dollar figure can never be produced
-- from an under-specified conversion record.

alter table conversion_multipliers alter column driver_id            set not null;
alter table conversion_multipliers alter column crop_id              set not null;
alter table conversion_multipliers alter column region_id            set not null;
alter table conversion_multipliers alter column ledger_line_category set not null;
alter table conversion_multipliers alter column crop_year_id         set not null;
