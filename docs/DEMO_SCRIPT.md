# Demo Script — Margin Consequence Engine

A ~7-minute walkthrough. The single message to land: **the engine is
deterministic before it is articulate** — every number, urgency, and posture is
decided by rules and math in the backend, and the LLM only ever explains a
result it was handed, never produces one.

Before you start:

```bash
# 1. Make sure a current snapshot exists
./scripts/run_engine_local.sh

# 2. (Optional) process a demo event + generate a brief so the brief page and
#    audit trail have live content — see "Generating a brief" at the end.

# 3. Frontend
cd frontend && npm run dev   # http://localhost:3000
```

---

## 1. Rotation Overview (the home screen) — ~2 min

Open `http://localhost:3000`.

- **Lead with the thesis.** "This is a margin consequence engine for a 50/50
  corn/soybean rotation in central Illinois. It reads external signals and turns
  them into auditable changes in margin posture — deterministically, before any
  language model is involved."
- **Dataset badge** (under the title): point out it says *Normalized estimate —
  not a live feed*. "Every figure in the app is honestly labeled for where it
  came from. Nothing here pretends to be live market data when it isn't."
- **Data-quality key** (expand it): three groups — real, deterministic/modeled,
  seeded. "This vocabulary is enforced in the database, not just the UI."
- **Rotation Margin Map:** corn and soy are *always* shown side by side — the
  product's value is the changing relative posture between the two crops, never
  one crop alone. Walk the rows: expected return, margin buffer, ROI. Note the
  urgency and confidence chips per crop.
- **Rotation posture + pivot indicator:** "Posture is a deterministic majority
  vote across margin, ROI, and buffer spreads — plus the soy:corn price ratio as
  an independent check. The engine decides this; the UI only displays it."

## 2. Driver Pressure Board — ~1 min

Scroll down.

- "These are the external events the system tracks — fertilizer, diesel,
  weather, trade, interest rates. Each is tagged with its data quality."
- Point to an event with a processed impact (e.g. the anhydrous ammonia shock
  shows a directed $/acre chip). "Events that have been processed show their
  computed margin impact; unprocessed ones say so honestly rather than faking a
  number."
- Click the anhydrous ammonia event → **Signal Detail**.

## 3. Signal Detail — the audit trail for one event — ~1.5 min

- **Event → driver impact:** "One impact record per driver — a shared event is
  processed exactly once (Guardrail 2.7)."
- **Crop-specific vectors:** corn takes the nitrogen hit (a real $/acre figure,
  backed by a conversion record); soybeans are explicitly neutral because they
  carry a $0 nitrogen ledger line — a legume fixes its own nitrogen. "Notice
  soy isn't 'directional down' — it's structurally zero. The engine says so, and
  can defend it."
- **Countervailing checks:** shown honestly as unevaluated open questions, not
  as evidence. "The system never pretends to have checked something it hasn't."

## 4. Weekly Brief — where the LLM finally appears — ~2 min

Back to overview → open the latest brief under **Weekly Briefs**.

- "This is the *only* place a language model touches the product, and even here
  it only writes prose. Watch every number."
- Read a line of the executive summary aloud, then match each figure to the
  structured facts: the −193.47 $/acre spread, the soy_favored posture, the
  21.95 $/acre nitrogen impact. "Every one of these traces back to a
  deterministic value. The model restated them; it did not compute them."
- **Top signals** are ranked by the engine (urgency, then dollar size), not by
  the model.
- **Confidence badge** on the brief is the *weakest* of its inputs — honest by
  construction.
- **Source audit trail** (bottom): typed provenance — which snapshots
  (deterministic), which real events, and the one LLM step — each with its own
  confidence label. "If anyone asks 'where did this brief come from,' the answer
  is right here."

## 5. Close — ~30 sec

"Nothing you saw was a language model deciding what matters. The materiality
gates, the urgency, the posture, the dollar impacts — all deterministic, all
tested, all auditable. The model's entire job was the last mile: turning a
finished, structured result into plain English a farm operator can read."

---

## Generating a brief (for live brief-page content)

```python
# from the repo root, in the project's Python env
from datetime import date
from decimal import Decimal
from backend import data_access as da
from backend.enums import Direction, Unit
from backend.event_processor import process_event
from backend.rag.signal_processor import narrate_event
from backend.rag.brief_generator import generate_brief, week_start_for

with da.get_conn() as conn:
    ev = da.fetch_event_by_headline(conn, "Anhydrous ammonia jumps")
    row = conn.execute("select rotation_id, crop_year_id from rotation_margin_snapshots "
                       "order by snapshot_date desc limit 1").fetchone()

process_event(ev.id, magnitude=Decimal("200"), magnitude_unit=Unit.USD_PER_TON,
              signal_direction=Direction.UP, reprocess_seed=True)
narrate_event(ev.id)                                    # Phase 8 narratives (LLM)
generate_brief(row["rotation_id"], row["crop_year_id"], week_start_for(date.today()))
```

Afterward, restore the honest empty state (the seed event and the demo brief are
reprocessable/regenerable — don't leave demo rows behind):

```python
from backend import data_access as da
with da.get_conn() as conn:
    ev = da.fetch_event_by_headline(conn, "Anhydrous ammonia jumps")
    conn.execute("delete from weekly_briefs where week_start = %s", (week_start_for(date.today()),))
    conn.execute("delete from consequence_maps where event_id = %s", (ev.id,))
    conn.execute("delete from event_driver_impacts where event_id = %s", (ev.id,))
    conn.commit()
```
