"""P6-08: drought category ingestion — U.S. Drought Monitor (USDM).

Source: SOURCE_REGISTRY.md "U.S. Drought Monitor (USDM)" row. Public REST
service, verified keyless (see the "Auth corrections" note in that doc — the
originally-listed NOAA CDO API turned out to require a free token; USDM does
not, and covers the exact confirmation metric driver_metadata.weather_yield
actually specifies: "US Drought Monitor category change").

Representative location: McLean County, IL (FIPS 17113) — the state's
largest corn/soybean-producing county by acreage, used here as a single
representative point for "central Illinois" (the region is a multi-county
farmdoc budget area, not one county; this is a documented simplification).

Unit note (verified against a live call, not assumed from docs): USDM's
statisticsType=1 ("traditional"/cumulative) reports county area in SQUARE
MILES per category, at-or-worse-than semantics (e.g. `d1` = area in D1 or
deeper). `none` is the area with no drought at all, so `none + d0` is always
the county's total land area within that same response row. We convert to
percent-of-county-area at ingestion using that self-consistent total — this
is arithmetic on one observation, not an external assumption, so it does not
need a conversion_multipliers record (contrast: converting a fertilizer
price into $/acre needs an assumed application rate from another source,
which is exactly what the Conversion Table exists to make explicit).
"""

import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

import requests

from backend import data_access as da
from backend.enums import SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

USDM_BASE = "https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByArea"
MCLEAN_COUNTY_FIPS = "17113"
LOOKBACK_DAYS = 90  # USDM publishes weekly; 90 days catches ~12 recent readings
PCT = Decimal("0.01")

# key -> (series name, description, USDM field for area at-or-worse-than this category)
SERIES = {
    "D0": ("central_il_drought_pct_d0plus", "Pct of McLean County, IL land area at or worse than D0 (abnormally dry)", "d0"),
    "D2": ("central_il_drought_pct_d2plus", "Pct of McLean County, IL land area at or worse than D2 (severe drought)", "d2"),
}


def fetch_usdm_rows(start: date, end: date) -> list[dict]:
    params = {
        "aoi": MCLEAN_COUNTY_FIPS,
        "startdate": start.strftime("%-m/%-d/%Y"),
        "enddate": end.strftime("%-m/%-d/%Y"),
        "statisticsType": "1",
    }
    resp = requests.get(USDM_BASE, params=params, headers={"Accept": "application/json"}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        raise ValueError(f"unexpected USDM response shape: {type(data)}")
    return data


def run(start: Optional[date] = None, end: Optional[date] = None) -> int:
    """Fetch and store recent drought-category observations. Returns the
    count of NEW rows written (re-running over already-covered dates is a
    safe no-op, per common.insert_observation)."""
    end = end or date.today()
    start = start or (end - timedelta(days=LOOKBACK_DAYS))

    rows = fetch_usdm_rows(start, end)
    if not rows:
        print(f"USDM: no rows returned for {start}..{end}", file=sys.stderr)
        return 0

    written = 0
    with da.get_conn() as conn:
        series_ids = {
            key: get_or_create_series(
                conn, name, SeriesType.WEATHER, Unit.PERCENT,
                source="USDA/USDM usdmdataservices.unl.edu (converted from sq-mi area to pct at ingestion — see module docstring)",
                frequency="weekly", description=desc,
            ).id
            for key, (name, desc, _field) in SERIES.items()
        }

        for row in rows:
            valid_start = row.get("validStart")
            none_area = row.get("none")
            d0_area = row.get("d0")
            if valid_start is None or none_area is None or d0_area is None:
                print(f"USDM: skipping malformed row (missing validStart/none/d0): {row}", file=sys.stderr)
                continue
            obs_date = date.fromisoformat(valid_start[:10])
            total_area = Decimal(str(none_area)) + Decimal(str(d0_area))
            if total_area <= 0:
                print(f"USDM: skipping {obs_date} — total area computed as {total_area}", file=sys.stderr)
                continue

            for key, series_id in series_ids.items():
                field = SERIES[key][2]
                raw_area = row.get(field)
                if raw_area is None:
                    continue
                pct = ((Decimal(str(raw_area)) / total_area) * 100).quantize(PCT, rounding=ROUND_HALF_UP)
                result = insert_observation(
                    conn, series_id, obs_date, pct, Unit.PERCENT,
                    source_url=f"{USDM_BASE}?aoi={MCLEAN_COUNTY_FIPS}",
                )
                if result:
                    written += 1

    print(f"USDM: {written} new observation(s) written across {len(rows)} weekly row(s)")
    return written


if __name__ == "__main__":
    run()
