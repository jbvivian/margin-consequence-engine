"""Engine-only entrypoint (P10): recompute today's snapshots without ingesting.

`python -m backend.ingestion.run_all` does ingestion AND the engine re-run;
this is the engine half on its own — used by scripts/run_engine_local.sh and
the run_engine.yml workflow. It writes a baseline snapshot for today from the
seeded ledgers + whatever derived price metrics already exist (the smoothing
waterfall carries forward, so real ingested prices are picked up automatically
if present). No LLM, no external API calls.
"""

from datetime import date


def main() -> None:
    from backend.snapshot_writer import write_snapshots

    today = date.today()
    run = write_snapshots(today, today.year)
    print(
        f"snapshots written for {today}: "
        f"posture={run.rotation_snapshot.rotation_posture}, "
        f"corn={run.corn_snapshot.confidence.value}, "
        f"soy={run.soy_snapshot.confidence.value}"
    )


if __name__ == "__main__":
    main()
