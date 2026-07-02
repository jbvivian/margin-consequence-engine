"""Phase 6: derived metrics (7-day average, 14-day EMA) and the Guardrail 2.5
smoothing waterfall. Pure-math tests need no DB; the waterfall lookup does.
"""

from datetime import date
from decimal import Decimal

import pytest

from backend.derived_metrics import EMA_ALPHA, RawPoint, compute_avg_7d, compute_ema_14d, get_smoothed_price


def pts(*pairs: tuple[str, str]) -> list[RawPoint]:
    return [RawPoint(date.fromisoformat(d), Decimal(v)) for d, v in pairs]


def test_avg_7d_single_point_is_itself():
    result = compute_avg_7d(pts(("2026-01-01", "10.00")))
    assert result[date(2026, 1, 1)] == Decimal("10.00")


def test_avg_7d_averages_within_trailing_window():
    # Two points 6 days apart: both fall in the second point's 7-day window.
    result = compute_avg_7d(pts(("2026-01-01", "10.00"), ("2026-01-07", "20.00")))
    assert result[date(2026, 1, 7)] == Decimal("15.00")


def test_avg_7d_excludes_points_outside_window():
    # 8 days apart: the first point falls OUTSIDE the second's 7-day window.
    result = compute_avg_7d(pts(("2026-01-01", "10.00"), ("2026-01-09", "20.00")))
    assert result[date(2026, 1, 9)] == Decimal("20.00")


def test_ema_14d_seeds_with_first_observation():
    result = compute_ema_14d(pts(("2026-01-01", "100.00")))
    assert result[date(2026, 1, 1)] == Decimal("100.00")


def test_ema_14d_matches_hand_calculation():
    # alpha = 2/15. ema1=100; ema2 = alpha*50 + (1-alpha)*100 (hand-verified).
    result = compute_ema_14d(pts(("2026-01-01", "100.00"), ("2026-01-08", "50.00")))
    expected = (EMA_ALPHA * Decimal("50.00") + (1 - EMA_ALPHA) * Decimal("100.00")).quantize(Decimal("0.01"))
    assert result[date(2026, 1, 8)] == expected


def test_ema_14d_smooths_a_spike_more_than_avg_7d_reacts():
    # A single-week spike moves avg_7d fully but only partially moves EMA —
    # exactly why the waterfall prefers EMA (Guardrail 2.6: a spot shock is a
    # signal, not automatically a change in the margin map).
    series = pts(("2026-01-01", "10.00"), ("2026-01-08", "10.00"), ("2026-01-15", "100.00"))
    avg = compute_avg_7d(series)
    ema = compute_ema_14d(series)
    assert avg[date(2026, 1, 15)] == Decimal("100.00")  # sparse window -> full jump
    assert ema[date(2026, 1, 15)] < Decimal("100.00")  # EMA lags the spike
    assert ema[date(2026, 1, 15)] > Decimal("10.00")


# --- waterfall lookup (db) ---------------------------------------------------


@pytest.mark.db
def test_waterfall_prefers_ema_over_avg_when_both_exist(db_conn):
    result = get_smoothed_price(db_conn, "central_il_drought_pct_d2plus", date(2023, 6, 27))
    assert result is not None
    assert result.tier == "ema_14d"
    assert result.confidence.value == "Normalized estimate"


@pytest.mark.db
def test_waterfall_none_before_any_history(db_conn):
    assert get_smoothed_price(db_conn, "central_il_drought_pct_d2plus", date(2000, 1, 1)) is None


@pytest.mark.db
def test_waterfall_none_for_unpopulated_series(db_conn):
    # A series name that can never legitimately exist — proves the "no
    # price_series row at all" path, independent of which real series happen
    # to be populated at test-run time (deliberately NOT central_il_corn_cash_bid:
    # that series is populated once usda_ams_illinois_grain.py has been run
    # with a real key, which happens as of Phase 6 — asserting None against a
    # real, live series name is exactly the trap that broke this test once
    # already; see the BASELINE_DATE comment in test_snapshot_writer.py).
    assert get_smoothed_price(db_conn, "nonexistent_test_series_xyz", date.today()) is None
