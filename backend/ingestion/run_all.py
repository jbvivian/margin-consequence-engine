"""P6-10: local orchestrator for ingestion.

Runs every automated worker, tolerating individual failures (a missing key or
a down upstream API should never block the others — each failure is reported,
not swallowed), then recomputes derived metrics and re-runs the engine so the
snapshot tables reflect whatever new raw data just landed (P6-11).

fertilizer_manual.py and source_event_manual.py are NOT run here — they are
manual-entry tools by design (SOURCE_REGISTRY.md), invoked deliberately by a
person reading a report, not on a schedule.
"""

import sys
import traceback
from datetime import date

from backend import data_access as da
from backend.derived_metrics import recompute_all_series
from backend.ingestion import eia_diesel, interest_rates, usda_ams_illinois_grain, weather_drought
from backend.snapshot_writer import write_snapshots

AUTOMATED_WORKERS = [
    ("USDA AMS grain bids", usda_ams_illinois_grain.run),
    ("EIA diesel", eia_diesel.run),
    ("FRED interest rate", interest_rates.run),
    ("USDM drought", weather_drought.run),
]


def run(re_run_engine: bool = True) -> dict[str, str]:
    results: dict[str, str] = {}

    for name, worker in AUTOMATED_WORKERS:
        try:
            n = worker()
            results[name] = f"ok ({n} new observation(s))"
        except Exception as e:  # noqa: BLE001 — deliberately broad: one worker's
            # failure (network, missing key, upstream schema change) must never
            # take down the others in the same run.
            results[name] = f"FAILED: {e}"
            print(f"[run_all] {name} failed:", file=sys.stderr)
            traceback.print_exc()

    with da.get_conn() as conn:
        derived = recompute_all_series(conn)
    results["derived metrics"] = f"ok ({len(derived)} series recomputed)"

    if re_run_engine:
        try:
            snap = write_snapshots(date.today(), date.today().year)
            results["engine re-run"] = (
                f"ok (posture={snap.rotation_snapshot.rotation_posture}, "
                f"corn confidence={snap.corn_snapshot.confidence}, "
                f"soy confidence={snap.soy_snapshot.confidence})"
            )
        except Exception as e:  # noqa: BLE001
            results["engine re-run"] = f"FAILED: {e}"
            print("[run_all] engine re-run failed:", file=sys.stderr)
            traceback.print_exc()

    return results


if __name__ == "__main__":
    results = run()
    print("\n=== run_all summary ===")
    for name, outcome in results.items():
        print(f"  {name}: {outcome}")
