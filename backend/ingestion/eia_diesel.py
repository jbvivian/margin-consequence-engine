"""P6-05: diesel price ingestion — EIA (U.S. Energy Information Administration).

Source: SOURCE_REGISTRY.md "EIA" row — No. 2 diesel retail price, drives the
fuel/diesel driver. Series ID and endpoint verified against EIA's own dnav
tool and cross-referenced independently via FRED's mirrored series
(GASDESLSMWW), not assumed from memory:

  EMD_EPD2D_PTE_R20_DPG — "Weekly Midwest (PADD 2) No 2 Diesel Retail Prices"
  (Dollars per Gallon). PADD 2 = the Midwest petroleum district, which
  includes Illinois; EIA does not publish a state-level retail diesel series,
  so PADD 2 is the closest defensible geographic match — documented here as
  a simplification, same pattern as the drought-monitor representative
  county.

EIA API v2 route structure confirmed from https://www.eia.gov/opendata/documentation.php:
  https://api.eia.gov/v2/petroleum/pri/gnd/data
    ?api_key=...&frequency=weekly&data[]=value&facets[series][]=EMD_EPD2D_PTE_R20_DPG
Response shape: {"response": {"data": [{"period": "YYYY-MM-DD", "value": ..., ...}]}}.
NEEDS-LIVE-VERIFICATION: the exact sub-route (pri/gnd vs pri/dsl or similar)
was inferred from the documented hierarchical structure, not confirmed
against a live authenticated call — see the module docstring pattern used in
usda_ams_illinois_grain.py for why that is an accepted, clearly-flagged gap.
"""

import sys
from datetime import date
from decimal import Decimal

import requests

from backend import data_access as da
from backend.config import settings
from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

EIA_SERIES_ID = "EMD_EPD2D_PTE_R20_DPG"
EIA_ROUTE = "petroleum/pri/gnd"  # NEEDS-LIVE-VERIFICATION, see module docstring
SERIES_NAME = "central_il_diesel_no2_padd2"
SERIES_DESC = "EIA weekly Midwest (PADD 2) No. 2 diesel retail price, USD/gallon — used as the central IL diesel proxy"


def _require_api_key() -> str:
    if not settings.eia_api_key:
        raise RuntimeError(
            "EIA_API_KEY not set in .env — register at https://www.eia.gov/opendata/register.php "
            "(free, near-instant) and add the key before running this worker."
        )
    return settings.eia_api_key


def fetch_rows() -> list[dict]:
    api_key = _require_api_key()
    resp = requests.get(
        f"https://api.eia.gov/v2/{EIA_ROUTE}/data",
        params={
            "api_key": api_key,
            "frequency": "weekly",
            "data[]": "value",
            "facets[series][]": EIA_SERIES_ID,
            "sort[0][column]": "period",
            "sort[0][direction]": "desc",
            "length": "26",  # ~6 months of weekly data
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    rows = payload.get("response", {}).get("data")
    if rows is None:
        raise ValueError(f"unexpected EIA response shape: top-level keys {list(payload.keys())}")
    return rows


def run() -> int:
    rows = fetch_rows()
    if not rows:
        print("EIA: no rows returned", file=sys.stderr)
        return 0

    written = 0
    with da.get_conn() as conn:
        series = get_or_create_series(
            conn, SERIES_NAME, SeriesType.DIESEL, Unit.USD_PER_GALLON,
            source=f"EIA API v2, series {EIA_SERIES_ID}", frequency="weekly",
            description=SERIES_DESC,
        )
        for row in rows:
            period = row.get("period")
            value = row.get("value")
            if period is None or value is None:
                continue
            obs_date = date.fromisoformat(str(period)[:10])
            result = insert_observation(
                conn, series.id, obs_date, Decimal(str(value)), Unit.USD_PER_GALLON,
                source_url=f"https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s={EIA_SERIES_ID}&f=W",
                confidence=ConfidenceLevel.CONFIRMED,
            )
            if result:
                written += 1

    print(f"EIA: {written} new observation(s) written")
    return written


if __name__ == "__main__":
    run()
