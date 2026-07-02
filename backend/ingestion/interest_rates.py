"""P6-07: interest-rate proxy ingestion — FRED (Federal Reserve Economic Data).

Source: SOURCE_REGISTRY.md "Interest-rate proxy (Federal Reserve / FRED)" row
— feeds the interest/working-capital driver and the strong_jobs_report test
scenario. Series choice and endpoint verified via search against FRED's own
series pages, not assumed from memory:

  WPRIME — "Bank Prime Loan Rate" (weekly). Ag operating loans are commonly
  priced as Prime + a spread, making Prime a standard, defensible proxy —
  documented here as a simplification (same pattern as the diesel PADD-2
  proxy and the drought representative county): the real farm operating loan
  rate a producer pays is lender- and relationship-specific and not itself
  published anywhere free.

Endpoint: https://api.stlouisfed.org/fred/series/observations
  ?series_id=WPRIME&api_key=...&file_type=json
Response shape: {"observations": [{"date": "YYYY-MM-DD", "value": "..."}]}.
This is FRED's long-stable, extensively documented v2 API — higher
confidence than the EIA sub-route guess, but still unverified against a live
authenticated call (no key was available while writing this).
"""

import sys
from datetime import date
from decimal import Decimal

import requests

from backend import data_access as da
from backend.config import settings
from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

FRED_SERIES_ID = "WPRIME"
SERIES_NAME = "us_bank_prime_loan_rate"
SERIES_DESC = "FRED Bank Prime Loan Rate (weekly) — operating loan rate proxy for the interest/working-capital driver"


def _require_api_key() -> str:
    if not settings.fred_api_key:
        raise RuntimeError(
            "FRED_API_KEY not set in .env — register at https://fred.stlouisfed.org/docs/api/api_key.html "
            "(free, near-instant) and add the key before running this worker."
        )
    return settings.fred_api_key


def fetch_observations(limit: int = 26) -> list[dict]:
    api_key = _require_api_key()
    resp = requests.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={
            "series_id": FRED_SERIES_ID,
            "api_key": api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": limit,
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    observations = payload.get("observations")
    if observations is None:
        raise ValueError(f"unexpected FRED response shape: top-level keys {list(payload.keys())}")
    return observations


def run() -> int:
    observations = fetch_observations()
    if not observations:
        print("FRED: no observations returned", file=sys.stderr)
        return 0

    written = 0
    with da.get_conn() as conn:
        series = get_or_create_series(
            conn, SERIES_NAME, SeriesType.INTEREST_RATE, Unit.PERCENT,
            source=f"FRED API, series {FRED_SERIES_ID}", frequency="weekly",
            description=SERIES_DESC,
        )
        for obs in observations:
            raw_date = obs.get("date")
            raw_value = obs.get("value")
            if raw_date is None or raw_value in (None, "."):  # FRED uses "." for missing
                continue
            result = insert_observation(
                conn, series.id, date.fromisoformat(raw_date), Decimal(str(raw_value)), Unit.PERCENT,
                source_url=f"https://fred.stlouisfed.org/series/{FRED_SERIES_ID}",
                confidence=ConfidenceLevel.CONFIRMED,
            )
            if result:
                written += 1

    print(f"FRED: {written} new observation(s) written")
    return written


if __name__ == "__main__":
    run()
