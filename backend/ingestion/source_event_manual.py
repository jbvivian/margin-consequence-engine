"""P6-09: manual source event entry.

Per SOURCE_REGISTRY.md ("Macro and event sources (v1: manually curated)") and
Guardrail 10: v1 source events are hand-entered, never auto-ingested from
free-text news. A source event is only created when it can be mapped to a
specific driver at entry time — this tool enforces that by looking up the
driver by name and refusing to proceed if it doesn't exist, rather than
silently storing an unmapped event.

This tool creates the event only. It never processes it (that is
event_processor.process_event, Phase 7's formal pipeline) — a freshly
entered event is correctly shown as "not yet processed" until someone
deliberately runs it through processing, exactly like the seven seed
fixtures.
"""

import sys
from datetime import date
from typing import Optional

from backend import data_access as da
from backend.enums import ConfidenceLevel
from backend.schemas import SourceEventRead


def enter_event(
    event_type: str,
    headline: str,
    event_date: date,
    driver_name: str,
    confidence: ConfidenceLevel,
    description: Optional[str] = None,
    source_url: Optional[str] = None,
) -> SourceEventRead:
    """Create one source event, driver-mapped at entry time.

    Raises LookupError if driver_name doesn't exist — an event must map to a
    known driver before it can be stored (Guardrail 10), never created
    unmapped and fixed up later.
    """
    with da.get_conn() as conn:
        driver = da.fetch_driver(conn, driver_name)  # raises LookupError if unknown

        row = conn.execute(
            """insert into source_events
                 (event_type, headline, description, source_url, event_date,
                  driver_id, confidence, is_seed)
               values (%s,%s,%s,%s,%s,%s,%s,false) returning *""",
            (event_type, headline, description, source_url, event_date,
             driver.id, confidence.value),
        ).fetchone()
        conn.commit()
        return SourceEventRead.model_validate(row)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        print(
            "usage: python3 -m backend.ingestion.source_event_manual "
            "<event_type> <driver_name> <event_date YYYY-MM-DD> <headline>",
            file=sys.stderr,
        )
        sys.exit(1)
    event_type, driver_name, event_date_str, headline = sys.argv[1:5]
    event = enter_event(
        event_type=event_type,
        headline=headline,
        event_date=date.fromisoformat(event_date_str),
        driver_name=driver_name,
        confidence=ConfidenceLevel.MANUAL,
    )
    print(f"created source_event {event.id}: {event.headline!r}")
