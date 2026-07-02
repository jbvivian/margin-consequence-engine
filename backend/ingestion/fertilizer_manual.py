"""P6-06: manual/CSV fertilizer price entry.

Source: SOURCE_REGISTRY.md "Fertilizer price (manual/CSV)" row — no reliable
free public API for regional fertilizer pricing exists, so entries come from
a human reading a published index (DTN, Profercy, or farmdoc's own price
series) and typing/importing the figure. This is the one ingestion worker
that is NOT an automated pull; it is a validated, audited entry point.

Every observation goes in with confidence='Manual input' — never 'Confirmed
observation' — per Guardrail 9 (the demo must distinguish real/automated
observation from a human-entered one). Guardrail 2.3 (append-only) still
applies: the DB trigger enforces it regardless of entry method.
"""

import csv
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

from backend import data_access as da
from backend.enums import ConfidenceLevel, SeriesType, Unit
from backend.ingestion.common import get_or_create_series, insert_observation

FERTILIZER_SERIES = {
    "nitrogen": ("central_il_anhydrous_ammonia", "Anhydrous ammonia (82% N), central Illinois, USD/ton", Unit.USD_PER_TON),
    "phosphorus": ("central_il_dap", "DAP (diammonium phosphate), central Illinois, USD/ton", Unit.USD_PER_TON),
    "potash": ("central_il_potash", "Potash, central Illinois, USD/ton", Unit.USD_PER_TON),
}


def enter_observation(
    nutrient: str,
    obs_date: date,
    value: Decimal,
    source_url: str,
    source_name: str,
) -> bool:
    """One manually-entered fertilizer price point. Returns True if a new row
    was written, False if that (series, date) already exists (idempotent)."""
    if nutrient not in FERTILIZER_SERIES:
        raise ValueError(f"unknown nutrient {nutrient!r} — expected one of {list(FERTILIZER_SERIES)}")
    name, desc, unit = FERTILIZER_SERIES[nutrient]

    with da.get_conn() as conn:
        series = get_or_create_series(
            conn, name, SeriesType.FERTILIZER, unit,
            source=f"Manual entry, cited source: {source_name}",
            frequency="manual, as available", description=desc,
        )
        result = insert_observation(
            conn, series.id, obs_date, value, unit,
            source_url=source_url, confidence=ConfidenceLevel.MANUAL,
        )
    return result is not None


def import_csv(path: Path) -> tuple[int, int]:
    """CSV columns: nutrient,obs_date,value,source_url,source_name.
    Returns (written, skipped)."""
    written = skipped = 0
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            ok = enter_observation(
                nutrient=row["nutrient"],
                obs_date=datetime.strptime(row["obs_date"], "%Y-%m-%d").date(),
                value=Decimal(row["value"]),
                source_url=row["source_url"],
                source_name=row["source_name"],
            )
            written += int(ok)
            skipped += int(not ok)
    return written, skipped


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python3 -m backend.ingestion.fertilizer_manual <path/to/prices.csv>", file=sys.stderr)
        sys.exit(1)
    w, s = import_csv(Path(sys.argv[1]))
    print(f"fertilizer_manual: {w} written, {s} skipped (already present)")
