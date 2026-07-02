"""P6-01/P6-02: USDA AMS Illinois Grain Bids — corn/soybean cash bids.

Source: SOURCE_REGISTRY.md "USDA AMS Market News" row, report 3192
("Illinois Grain Bids"). Access confirmed live: marsapi.ams.usda.gov returns
a clean, structured 403 without a key on every endpoint, including /help
(see the "Auth corrections" note in SOURCE_REGISTRY.md). Auth is HTTP Basic
with the API key as username and a blank password.

Response shape, confirmed against a real authenticated call (an earlier draft
of this module guessed at structured avg_price/low_price/high_price fields,
which do not exist for this report — corrected after seeing the real
response, the same "build carefully, verify live, fix fast" pattern
weather_drought.py's field names went through): `/reports/3192` returns one
row per historical report EDITION (1,590+ editions, going back years), each
carrying report metadata plus a free-text `report_narrative` field —
this report's data genuinely never left its original narrative-report
format when it was exposed as an API. A real example:

    report_narrative: "Country Elevator-Central Illinois Average Price: \\n
                        Corn: 4.08 (-14U)  Soybeans: 11.25  (-8Q)"

parse_narrative_prices() regex-extracts the two headline prices. The
parenthetical (e.g. "(-14U)") is a AMS change/condition code, not part of the
price, and is discarded — only the price itself becomes the observation.

LOOKBACK_DAYS caps the initial pull: 1,590 editions is years of history, and
price_observations is append-only (nothing written here can be un-written).
Backfilling years of real data in one shot is a decision worth a deliberate
choice, not a silent default — 180 days gives a useful multi-month view
without that commitment. Re-running with a larger window later only adds
rows for dates not already covered (idempotent).
"""

import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal

import requests

from backend import data_access as da
from backend.config import settings
from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

MARS_BASE = "https://marsapi.ams.usda.gov/services/v1.2"
ILLINOIS_GRAIN_BIDS_REPORT = "3192"
LOOKBACK_DAYS = 180

COMMODITY_SERIES = {
    "Corn": ("central_il_corn_cash_bid", "USDA AMS Illinois Grain Bids (report 3192), Country Elevator-Central Illinois average, USD/bushel"),
    "Soybeans": ("central_il_soybean_cash_bid", "USDA AMS Illinois Grain Bids (report 3192), Country Elevator-Central Illinois average, USD/bushel"),
}

NARRATIVE_PATTERNS = {
    "Corn": re.compile(r"Corn:\s*([\d.]+)", re.IGNORECASE),
    "Soybeans": re.compile(r"Soybeans?:\s*([\d.]+)", re.IGNORECASE),
}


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
    if isinstance(data, dict):
        for key in ("results", "data", "report"):
            if key in data and isinstance(data[key], list):
                return data[key]
        raise ValueError(f"unexpected USDA AMS response shape: dict with keys {list(data.keys())}")
    if isinstance(data, list):
        return data
    raise ValueError(f"unexpected USDA AMS response shape: {type(data)}")


def parse_narrative_prices(narrative: str) -> dict[str, Decimal]:
    """Extract {commodity: price} from a report_narrative string. Missing
    commodities are simply absent from the result — not every edition
    necessarily quotes both."""
    found = {}
    for commodity, pattern in NARRATIVE_PATTERNS.items():
        m = pattern.search(narrative)
        if m:
            found[commodity] = Decimal(m.group(1))
    return found


def run(lookback_days: int = LOOKBACK_DAYS) -> int:
    rows = fetch_report_rows()
    if not rows:
        print("USDA AMS: no rows returned from report 3192", file=sys.stderr)
        return 0

    if "report_date" not in rows[0] or "report_narrative" not in rows[0]:
        raise ValueError(
            f"USDA AMS: expected fields report_date/report_narrative not found. "
            f"Actual keys in first row: {sorted(rows[0].keys())}. "
            "The report's response shape may have changed — update this module."
        )

    cutoff = date.today() - timedelta(days=lookback_days)
    written = 0
    with da.get_conn() as conn:
        series_ids = {
            commodity: get_or_create_series(
                conn, name, SeriesType.CASH_BID, Unit.USD_PER_BUSHEL,
                source="USDA AMS Market News, report 3192 (Illinois Grain Bids)",
                frequency="daily", description=desc,
            ).id
            for commodity, (name, desc) in COMMODITY_SERIES.items()
        }

        for row in rows:
            raw_date = row.get("report_date")
            narrative = row.get("report_narrative")
            if not raw_date or not narrative or row.get("final_ind") != "Final":
                continue
            obs_date = datetime.strptime(raw_date, "%m/%d/%Y").date()
            if obs_date < cutoff:
                continue

            prices = parse_narrative_prices(narrative)
            for commodity, price in prices.items():
                result = insert_observation(
                    conn, series_ids[commodity], obs_date, price, Unit.USD_PER_BUSHEL,
                    source_url="https://mymarketnews.ams.usda.gov/viewReport/3192",
                    confidence=ConfidenceLevel.CONFIRMED,
                )
                if result:
                    written += 1

    print(f"USDA AMS: {written} new observation(s) written (last {lookback_days} days)")
    return written


if __name__ == "__main__":
    run()
