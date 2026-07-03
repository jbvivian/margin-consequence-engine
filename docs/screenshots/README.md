# Screenshots

Visual documentation for the demo (P10-14). Capture these from the running
frontend (`cd frontend && npm run dev`, then `http://localhost:3000`) at a
desktop width (~1280px). Follow `docs/DEMO_SCRIPT.md` for the state each shot
should be in — in particular, generate a brief first so the brief page and its
audit trail have real content (see the demo script's "Generating a brief").

Suggested shots (save alongside this file with these names):

| File | Screen | What it should show |
|---|---|---|
| `01-overview.png` | `/` | Rotation Margin Map + the dataset provenance badge + the (expanded) data-quality key |
| `02-driver-board.png` | `/` (scrolled) | Driver Pressure Board with the processed anhydrous-ammonia event showing its directed $/acre chip |
| `03-signal-detail.png` | `/signals/[id]` | The anhydrous-ammonia signal: event→driver impact, both crop vectors (corn priced, soy explicit-neutral), countervailing checks |
| `04-weekly-brief.png` | `/briefs/[id]` | A generated brief: prose sections, engine-ranked top signals, confidence badge |
| `05-audit-trail.png` | `/briefs/[id]` (bottom) | The typed source audit trail — assumption/event/llm_explanation chips with confidence labels |

Keep them current: if the UI changes materially, recapture. These are demo
aids, not test fixtures — nothing in the app depends on them.
