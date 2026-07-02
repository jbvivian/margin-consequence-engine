"""P6-01/P6-02: USDA AMS Illinois Grain Bids — corn/soybean cash bids.

Source: SOURCE_REGISTRY.md "USDA AMS Market News" row, report 3192
("Illinois Grain Bids"). Access method and endpoint verified live (this
module's own testing found marsapi.ams.usda.gov reachable and returning a
clean, structured 403 without a key on every endpoint, including /help) —
see the "Auth corrections" note in SOURCE_REGISTRY.md. Auth is HTTP Basic
with the API key as username and a blank password (confirmed via USDA's own
"Basic Instructions" / "Setting up a MMN Account" documentation).

NEEDS-LIVE-VERIFICATION: the exact JSON field names below (REPORT_FIELD_*)
are the standard MARS report field names used across most USDA Market News
report types, but report 3192's exact schema has not been confirmed against
a live authenticated response (no key was available while writing this — see
config.settings.usda_ams_api_key). parse_report_rows() fails loudly, listing
the actual keys it saw, if none of the expected field names match — the
first live run should be treated as a verification step, not a guaranteed
match. This is the same "build carefully, verify live, fix fast" pattern
weather_drought.py's field names went through (its first guess used
ValidStart/D0; the real API used lowercase validStart/d0).

Writes to the price_series names snapshot_writer.py's smoothing waterfall
already expects: central_il_corn_cash_bid, central_il_soybean_cash_bid
(backend.snapshot_writer.CASH_BID_SERIES).
"""

import sys
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

import requests

from backend import data_access as da
from backend.config import settings
from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

MARS_BASE = "https://marsapi.ams.usda.gov/services/v1.2"
ILLINOIS_GRAIN_BIDS_REPORT = "3192"
CENTS = Decimal("0.01")

COMMODITY_SERIES = {
    "Corn": ("central_il_corn_cash_bid", "USDA AMS Illinois Grain Bids (report 3192), corn, USD/bushel, mean of reported bids"),
    "Soybeans": ("central_il_soybean_cash_bid", "USDA AMS Illinois Grain Bids (report 3192), soybeans, USD/bushel, mean of reported bids"),
}

# Candidate field names, most-likely first — see NEEDS-LIVE-VERIFICATION above.
REPORT_FIELD_DATE = ("report_date", "reportDate", "published_date")
REPORT_FIELD_COMMODITY = ("commodity", "class", "class_desc", "commodity_name")
REPORT_FIELD_AVG_PRICE = ("avg_price", "average_price", "price_avg")
REPORT_FIELD_LOW_PRICE = ("low_price", "price_low")
REPORT_FIELD_HIGH_PRICE = ("high_price", "price_high")


def _first_present(row: dict, candidates: tuple[str, ...]) -> Optional[str]:
    for key in candidates:
        if key in row and row[key] not in (None, ""):
            return key
    return None


def _require_api_key() -> str:
    if not settings.usda_ams_api_key:
        raise RuntimeError(
            "USDA_AMS_API_KEY not set in .env — register at "
            "https://mymarketnews.ams.usda.gov (free) and add the key before running this worker."
        )
    return settings.usda_ams_api_key


def fetch_report_rows() -> list[dict]:
    api_key = _require_api_key()
    resp = requests.get(
        f"{MARS_BASE}/reports/{ILLINOIS_GRAIN_BIDS_REPORT}",
        auth=(api_key, ""),
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    # MARS reports are documented to return either a bare list or a dict
    # wrapping the list under "results" depending on report type — handle both.
    if isinstance(data, dict):
        for key in ("results", "data", "report"):
            if key in data and isinstance(data[key], list):
                return data[key]
        raise ValueError(f"unexpected USDA AMS response shape: dict with keys {list(data.keys())}")
    if isinstance(data, list):
        return data
    raise ValueError(f"unexpected USDA AMS response shape: {type(data)}")


def parse_row_price(row: dict) -> Optional[Decimal]:
    """One reported bid's representative price: avg if present, else the
    midpoint of low/high. Returns None if neither is present on this row."""
    avg_key = _first_present(row, REPORT_FIELD_AVG_PRICE)
    if avg_key:
        return Decimal(str(row[avg_key]))
    low_key = _first_present(row, REPORT_FIELD_LOW_PRICE)
    high_key = _first_present(row, REPORT_FIELD_HIGH_PRICE)
    if low_key and high_key:
        return ((Decimal(str(row[low_key])) + Decimal(str(row[high_key]))) / 2).quantize(CENTS, rounding=ROUND_HALF_UP)
    return None


def run() -> int:
    rows = fetch_report_rows()
    if not rows:
        print("USDA AMS: no rows returned from report 3192", file=sys.stderr)
        return 0

    date_key = _first_present(rows[0], REPORT_FIELD_DATE)
    commodity_key = _first_present(rows[0], REPORT_FIELD_COMMODITY)
    if date_key is None or commodity_key is None:
        raise ValueError(
            f"USDA AMS: none of the expected date/commodity fields found. "
            f"Actual keys in first row: {sorted(rows[0].keys())}. "
            "Update REPORT_FIELD_DATE / REPORT_FIELD_COMMODITY in this module."
        )

    by_commodity_date: dict[tuple[str, date], list[Decimal]] = {}
    for row in rows:
        commodity = str(row.get(commodity_key, "")).strip()
        if commodity not in COMMODITY_SERIES:
            continue
        raw_date = row.get(date_key)
        if not raw_date:
            continue
        obs_date = datetime.fromisoformat(str(raw_date)[:10]).date()
        price = parse_row_price(row)
        if price is None:
            continue
        by_commodity_date.setdefault((commodity, obs_date), []).append(price)

    written = 0
    with da.get_conn() as conn:
        for (commodity, obs_date), prices in by_commodity_date.items():
            name, desc = COMMODITY_SERIES[commodity]
            series = get_or_create_series(
                conn, name, SeriesType.CASH_BID, Unit.USD_PER_BUSHEL,
                source="USDA AMS Market News, report 3192 (Illinois Grain Bids)",
                frequency="daily", description=desc,
            )
            mean_price = (sum(prices) / Decimal(len(prices))).quantize(CENTS, rounding=ROUND_HALF_UP)
            result = insert_observation(
                conn, series.id, obs_date, mean_price, Unit.USD_PER_BUSHEL,
                source_url="https://mymarketnews.ams.usda.gov/viewReport/3192",
                confidence=ConfidenceLevel.CONFIRMED,
            )
            if result:
                written += 1

    print(f"USDA AMS: {written} new observation(s) written")
    return written


if __name__ == "__main__":
    run()
