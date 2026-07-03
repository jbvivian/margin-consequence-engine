# HANDOFF — Central Illinois Corn/Soybean Margin Consequence Engine

Written 2026-07-02, after Phase 7, for a fresh session picking this up with
no memory of how it was built. Read `docs/ARCHITECTURE_GUARDRAILS.md` first —
it is the canonical source of design rules and this document assumes it.

## What this is, in one paragraph

A ledger-first consequence engine for a 50/50 corn/soybean rotation on
central Illinois farmland. External signals (prices, weather, trade events,
input costs) become deterministic, auditable changes in margin posture —
computed entirely in Python/SQL, before any LLM is involved. The core thesis,
repeated throughout the codebase in comments: **the engine is deterministic
before it is articulate.** Nothing built so far has an LLM in it. Phase 8 is
the first time one appears, and even then it only narrates — it cannot alter
materiality, urgency, or posture, all of which are already decided by code.

## Status snapshot

| Phase | Name | Status |
|---|---|---|
| 0 | Architecture Guardrails | ✅ Complete |
| 1 | Database Foundation | ✅ Complete |
| 2 | Pydantic Schemas | ✅ Complete |
| 3 | Deterministic Engine | ✅ Complete |
| 4 | Unit & Scenario Tests | ✅ Complete |
| 5 | Minimal UI | ✅ Complete |
| 6 | First Ingestion Workers | ✅ Complete |
| 7 | Shared Event Processing | ✅ Complete |
| 8 | Narrative & RAG Layer | ✅ Complete |
| 9 | Weekly Brief | ✅ Complete |
| 10 | Demo Hardening | ✅ Complete (screenshots = manual capture step) |

- **Repo:** [github.com/jbvivian/margin-consequence-engine](https://github.com/jbvivian/margin-consequence-engine) (private), all work merged to `main`. Each phase was built on its own branch (`phase-N-*`) and merged after review — those branches still exist on the remote if you need history, but `main` is current.
- **Tracker:** `~/Documents/Ag Signals/Master_devp_book_3.xlsx` (external to the repo — 6 sheets: Dashboard, Master Asset List, Build Phases, Claude Code Packages, Test Scenarios, Database Tables). **Close it in Excel before any script tries to write to it** — openpyxl can't write to a locked file, and there's no clean error, just a failure. 90/120 assets marked Done as of this handoff.
- **Tests:** 127/127 passing. `python3 -m pytest backend/tests -q` from repo root (~3min; hits the live hosted DB). `python3 -m pytest backend/tests -m "not db" -q` runs the 74 pure ones with no DB in under a second. **`python3` gotcha, concretely:** the interpreter with the project deps is `/opt/anaconda3/bin/python3` — a shell whose PATH wasn't initialized by `.zshrc`'s conda hook resolves `python3` to the system one, which has nothing installed.
- **Database:** hosted Supabase, project `margin-consequence-engine`, ref `vtgshxtmwfyymammaigh`, region us-east-2, Postgres 17.6. Linked (`supabase link` already run in this repo).

## Architecture at a glance

```
Supabase Postgres (24 tables, RLS enabled)
        ↑ read/write (service_role, bypasses RLS)   ↑ read-only (anon, RLS-enforced)
backend/ (Python 3.13, Decimal everywhere)     frontend/ (Next.js 16 App Router)
  ingestion/  → raw price_observations              reads deterministic snapshots only
  engine.py   → pure margin math                     no margin math in the browser
  event_processor.py → shared event → consequence maps
```

The canonical pipeline (Guardrail §3, and it's literally how the code is
organized): raw observation/source event → immutable storage → driver
classification → normalize into $/acre (or classify directional) →
materiality/timing/pivot gates → countervailing checks → crop-specific impact
vectors → consequence map → snapshot → (Phase 8+) narrative.

## Key architectural decisions — the "why," so you don't re-litigate them

1. **Ledger math is locked** (`ARCHITECTURE_GUARDRAILS.md` "Ledger Math
   Definitions", mirrored in `backend/engine.py`). Expected Revenue = yield ×
   smoothed price *only* — never summed ledger revenue lines, and government
   payments (ARC/PLC) are explicitly excluded via `include_in_metrics=false`.
   Margin Buffer (rev − operating cost) and Expected Return (rev − total
   cost) are distinct fields; don't conflate them. Operating Capital Base is
   9 named categories, category-driven not cost_class-driven, and excludes
   interest/land/depreciation on purpose (avoids double-counting cost of
   capital).

2. **Raw vs. derived separation is enforced by the database, not
   convention.** `price_observations` is append-only via a `BEFORE
   UPDATE/DELETE` trigger — it blocked *me*, connected as the DB owner, from
   deleting test rows. If you need to "fix" a bad observation, you can't;
   write a new one and let it speak for itself. `price_derived_metrics` is
   the opposite — fully recalculable, upserted on every
   `derived_metrics.recompute_series()` call.

3. **Rule of the Conversion Table** (Guardrail 2.8): all unit conversion
   lives in the single `conversion_multipliers` table (driver/crop/region/
   ledger_line/crop_year all `NOT NULL` as of migration 13 — tightened after
   a review found the model allowed under-specified records). No unit math
   anywhere else in Python. Missing/stale/wrong-unit/low-confidence record →
   `normalization.py` returns Directional Pressure Only, never a guessed
   number.

4. **The Guardrail 2.5 smoothing waterfall (VWAP → 14d EMA → 7d avg → seeded
   fallback) is real and live** — `derived_metrics.get_smoothed_price()`,
   wired into `snapshot_writer.py`. It was built and verified against its
   *fallback* path in Phase 6 before any real corn/soy price data existed,
   then fired correctly with zero further code changes the moment real data
   landed. **Gotcha:** the lookup does `metric_date <= as_of_date` (correct
   carry-forward behavior for the engine) — meaning **no future date is ever
   "safe" from real data** once ingestion has run for it. Golden-number tests
   must monkeypatch `snapshot_writer.get_smoothed_price` to `None`, not just
   pick a date far in the future (see `test_snapshot_writer.py`'s
   `seeded_price_only` fixture — this bit us once already).

5. **Pivot distance is a rotation-level concept, not a per-crop one.**
   `compute_crop_economics()` always returns `pivot_distance=None`; only
   `compute_rotation()` fills it in, because it depends on the *other* crop's
   return. Don't try to compute it earlier.

6. **Risk-adjusted posture is a true majority vote** (2-of-3 signals wins;
   "mixed" only on a genuine tie) — this was a real bug in an earlier draft
   (any single dissenting signal collapsed to "mixed," caught by an
   independent review), fixed in the hardening pass.

7. **RLS is enabled on every table; `anon` gets SELECT only, zero write
   policies** (migration 10). This is enforced by Postgres, verified by
   `test_rls.py` actually attempting writes with the anon client and
   confirming they're refused. The frontend's publishable key is safe to
   ship to the browser *because of this*, not by convention.

8. **`crop_scope` is the entry-time mechanism for "this event is about one
   crop specifically."** A driver's `affects_corn`/`affects_soy` flags are
   structural (confidence=High when a crop is excluded); `crop_scope` is an
   analyst's per-event judgment call (confidence=Manual when it excludes a
   crop). Both produce an explicit NEUTRAL vector, never silence.

9. **Consequence maps (Phase 7) are per-crop + one rotation-level rollup**
   (`crop_id = NULL`), 3 per processed event. The rollup is a lightweight
   *comparison of that one event's two vectors* — it deliberately does NOT
   re-run `engine.compute_rotation()`, which needs full ledger context event
   processing doesn't have. Don't conflate "what does this one event imply"
   with "what does the rotation look like today" (that's the snapshot's
   job).

10. **Countervailing checks stay honestly unevaluated unless there's a real,
    specific reason to trust an answer.** Only 3 of the 14 seeded drivers'
    checks are actually evaluable with what's ingested (2 structural ledger
    comparisons, 1 real-price-history comparison) — reviewed all 14
    deliberately rather than pattern-matching broadly. Don't add a 4th
    evaluator without checking it against real seeded data first; the first
    attempt at the price-comparison one had a real bug (comparing a value to
    itself) caught only by running it.

## What's complete (by phase)

- **P0** — 5 governing docs (`docs/`), all internally coherent (checked
  cross-doc consistency deliberately; 6 numbered fixes applied early on).
- **P1** — 23-table schema (`supabase/migrations/00-07`), seeded from real
  farmdoc 2026 central-IL budget data (not fabricated), 50/50 rotation,
  drivers, conversions.
- **P2** — `backend/schemas.py` + `enums.py`: strict Pydantic mirrors of
  every table, `extra="forbid"`, validators mirroring every SQL CHECK.
- **P3** — `backend/engine.py`, `normalization.py`, `materiality.py`,
  `event_processor.py`, `countervailing.py`, `snapshot_writer.py`: the full
  deterministic core.
- **P4** — 7 fixture JSONs (`backend/fixtures/`) + the original test suite,
  one per `TEST_SCENARIOS.md` row.
- **Hardening** (between P4 and P5) — two independent code reviews (Opus +
  ChatGPT), reconciled; fixed a real posture-voting bug, a signed-magnitude
  double-negation bug, RLS, and several data/doc drifts. Worth reading this
  commit if you want to see the kind of bug class this project is exposed
  to.
- **P5** — `frontend/`: Next.js 16 dashboard, reads snapshots only, verified
  in-browser (not just typechecked) — caught and fixed a real sign-display
  bug this way that the type-checker couldn't see.
- **P6** — `backend/ingestion/`: 4 automated workers (USDA AMS grain bids,
  EIA diesel, FRED interest rate, USDM drought) all live and verified
  against real external APIs, plus manual-entry tools. 349 real observations
  in the live DB. `derived_metrics.py` computes 7-day avg + 14-day EMA and
  feeds the waterfall.
- **P7** — `backend/consequence_map.py`: structured, deterministic
  consequence maps; `countervailing.py` upgraded with real (narrow, honest)
  evaluation.
- **P8** — `backend/rag/`: the first (and only) LLM involvement.
  `contract.py` (NarrativeInput frozen / NarrativeOutput five prose fields
  with `extra="forbid"` — Guardrail 2.11 as types, plus `input_hash()` for
  staleness), `prompt_template.py` (versioned, stored per narrative),
  `signal_processor.py` (assemble → one `messages.parse()` call on
  `claude-opus-4-8` → store ONLY into `narrative_explanations`, migration
  14: FK cascade from consequence_maps, no columns for deterministic
  values, anon SELECT-only). Verified live end-to-end on `nitrogen_shock`:
  every figure in the generated prose traced back verbatim to the
  structured input (the conversion detail lives in `normalization_reason`).
  Note: migration history needed `supabase migration repair --status
  applied 11 12 13` first — those were applied out-of-band earlier and the
  history table didn't know.
- **P9** — `backend/rag/brief_{contract,prompt,generator}.py`: the SECOND (and
  last) LLM boundary, deliberately identical in shape to P8.
  `brief_contract.py` (frozen `BriefInput` restating rotation/crop snapshot
  figures + the week's already-classified signals with their P8 narratives
  riding along; `BriefOutput` = six prose sections, `extra="forbid"`),
  `brief_prompt.py` (versioned, `BRIEF_PROMPT_VERSION`), `brief_generator.py`
  (assemble → one `messages.parse()` on `claude-opus-4-8` → store ONLY into
  `weekly_briefs` + `source_audit_trail`). **The engine stays deterministic
  before articulate:** `top_signals` (ranked by urgency, then numeric-over-
  directional, then $ size) and the overall `confidence` label (the *weakest*
  crop-snapshot confidence) are computed in Python — the LLM writes prose only,
  and `BriefOutput` has no field a posture/dollar/urgency/ranking could occupy.
  Migration 15 adds the provenance triple (`model_id`/`prompt_version`/
  `input_hash`) to `weekly_briefs`, symmetric with migration 14. Verified live
  end-to-end on the current week: every numeric token in the generated prose
  traced back to a structured input (snapshot figures, the 21.95 $/acre
  normalization, the $0 soy nitrogen line, the ±10.0/±0.01 posture bands from
  `summary_status`), rendered correctly in `/briefs/[id]` and the overview
  list, then all seed-event rows + the verification brief were cleaned back to
  0. Regeneration replaces (delete + insert under
  `unique(rotation_id, week_start)`; audit rows cascade). Scope note in the
  module docstring: v1 filters the week's signal maps by `generated_at` only
  (single rotation) — a second rotation would need a rotation filter there.

- **P10** — Demo hardening, in four clusters.
  *Frontend:* `AuditTrail.tsx` (reusable typed source_audit_trail view — used by
  `WeeklyBrief`), `DataQualityLegend.tsx` (the §9 provenance key on the
  overview), `ScenarioBadge.tsx` (provenance *indicator* — the weakest snapshot
  confidence; "indicator only" was the chosen scope, not a dataset switch), plus
  `SOURCE_TYPE_META`/`sourceTypeMeta` in formatters. Confidence labels (P10-03)
  were already implemented in Phase 5 and just confirmed.
  *Automation:* `.github/workflows/` — `run_tests.yml` (pure subset on push/PR
  with no secrets; full live-DB suite on manual dispatch), `ingest_prices.yml`,
  `run_engine.yml`. **All schedules are written but commented off** and the
  ingestion/engine ones are `workflow_dispatch`-only — the chosen posture was
  "workflows present, schedules OFF." To automate: uncomment the `schedule:`
  block AND add the repo secrets each workflow's `env:` lists.
  *Scripts + entrypoint:* `backend/run_engine.py` (engine-only entrypoint —
  `write_snapshots(today)`, no ingestion/LLM), `scripts/seed_db.sh`,
  `run_engine_local.sh`, and `reset_db.sh` (**destructive** — `supabase db reset
  --linked` behind a typed project-ref confirmation; never run it casually — it
  drops the schema, wiping even the append-only price_observations).
  `scripts/_run_sql.py` runs a .sql file via psycopg's libpq `exec_` (this
  machine has no `psql`). `generate_types.sh` predates P10.
  *Docs:* README rewritten for the hosted-Supabase reality (no local Docker) +
  a Running section; `docs/DEMO_SCRIPT.md`; `docs/screenshots/` scaffold + guide
  (actual PNG capture is a manual step).

## What remains

- **Nothing blocking** — the MVP build (Phases 0–10) is complete. Open follow-ups
  are optional: capture the demo screenshots (`docs/screenshots/README.md`
  lists them), and decide whether to enable the CI cron schedules (add secrets +
  uncomment). A future second rotation would need the brief's week-signal query
  to gain a rotation filter (noted in `brief_generator.py`).

## Key files

| Path | What |
|---|---|
| `docs/ARCHITECTURE_GUARDRAILS.md` | Canonical rules — read first, always |
| `docs/BUILD_SEQUENCE.md` | Canonical phase order (wins over any other doc's ordering) |
| `docs/TEST_SCENARIOS.md` | The 7 fixtures' expected behavior, incl. the v1-interpretation notes for river/drought |
| `docs/SOURCE_REGISTRY.md` | Approved external sources + the "Auth corrections" note (2 sources were wrongly documented as keyless) |
| `backend/engine.py` | Pure margin math, no I/O |
| `backend/event_processor.py` | Orchestrates one event → impacts → vectors → consequence maps |
| `backend/consequence_map.py` | Deterministic classification/templating (P7) |
| `backend/derived_metrics.py` | 7d avg / 14d EMA + the smoothing waterfall lookup |
| `backend/snapshot_writer.py` | Sole writer of `crop_margin_snapshots`/`rotation_margin_snapshots` |
| `backend/ingestion/run_all.py` | Orchestrator for all 4 automated workers + derived metrics + engine re-run |
| `backend/tests/conftest.py` | Fixture builders + `clean_processing` (purges test-only rows — extend this, don't bypass it, when adding new event-processing state) |
| `supabase/migrations/` | 15 migration files, numbered, apply in order |
| `backend/rag/brief_generator.py` | Weekly brief: assemble structured facts → one LLM call → weekly_briefs + source_audit_trail (P9) |
| `backend/run_engine.py` | Engine-only entrypoint (`python -m backend.run_engine`) — today's snapshots, no ingestion (P10) |
| `scripts/` | `seed_db.sh`, `run_engine_local.sh`, `reset_db.sh` (destructive, guarded), `generate_types.sh`, `_run_sql.py` |
| `.github/workflows/` | CI: `run_tests.yml` (auto), `ingest_prices.yml` + `run_engine.yml` (manual; cron off) |
| `docs/DEMO_SCRIPT.md` | ~7-min demo walkthrough + brief-generation snippet |
| `supabase/seed/` | Seed SQL — re-runnable (`ON CONFLICT DO NOTHING` / delete-then-insert patterns) |
| `frontend/lib/queries.ts` | The *only* place the frontend talks to Supabase |
| `scripts/generate_types.sh` | Regenerate `frontend/types/database.ts` after any schema change — **run this after any new migration** |

## Environment & credentials

`.env` (repo root, gitignored) currently has: `DATABASE_URL`,
`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
`EIA_API_KEY`, `FRED_API_KEY`, `USDA_AMS_API_KEY`, `ANTHROPIC_API_KEY` —
all set and verified against live calls. `USDA_NASS_QUICKSTATS_API_KEY`
is empty but nothing built so far needs it.

`frontend/.env.local` (gitignored) has the two `NEXT_PUBLIC_` values mirrored
from the anon key — regenerate from `.env` if it's ever missing, never
invent new values.

CLI tools (`gh`, `supabase`) are installed as raw binaries in `~/.local/bin`
(on `PATH` via `~/.zshrc`) — **this machine has no Homebrew and no Docker.**
Don't suggest `brew install` or a local Supabase stack; everything runs
against the hosted project.

## Gotchas (hard-won, don't re-learn these)

- **`.env.example` and `.env` are not auto-synced.** Adding a new key to the
  example file does not add it to the real file. This caused a real mix-up
  once (a key got pasted onto the wrong line because the intended line
  didn't exist yet) — after editing `.env.example`, immediately add the
  corresponding blank/real line to `.env` too.
- **The waterfall carries forward** — see decision #4 above. Any test
  asserting exact dollar figures against `write_snapshots()` needs to
  monkeypatch the price source, not just pick a "safe" date.
- **`consequence_maps` has no FK cascade from `event_driver_impacts`** —
  only from `source_events` (the rotation rollup has no single impact record
  to hang off). Any cleanup/reprocessing logic that deletes
  `event_driver_impacts` must *also* explicitly delete `consequence_maps`
  for that event, or rows orphan silently. Both `event_processor.py`'s
  reprocess path and `conftest.py`'s `clean_processing` fixture handle this
  now — if you add a third place that reprocesses events, it needs the same
  fix.
- **Field names and units from external APIs must be verified against a
  real live call, never assumed from documentation.** This bit us twice in
  Phase 6: USDM's fields turned out lowercase (`validStart`/`d0`, not
  `ValidStart`/`D0`) and in square miles, not percent; USDA AMS's grain-bid
  report has *no structured price fields at all* — prices are embedded in a
  free-text narrative string. Both required looking at one real response
  before trusting the parser.
- **Money is always `Decimal`, never `float`,** quantized consistently
  (`ROUND_HALF_UP` to cents for dollars, 4dp for ROI, 3dp for the price
  ratio). Materiality gates compare against the *unrounded* value
  (`usd_per_acre_unrounded`) specifically so a rounding choice can never flip
  a threshold decision.
- **`price_observations` truly cannot be deleted or updated**, even by the
  DB owner via direct SQL — the trigger fires regardless of role. If test
  data needs cleaning up, it has to be genuinely temporary rows in a
  protected date range (`TEST_SNAPSHOT_DATES` in `conftest.py`), not
  observations.
- **`source_audit_trail.source_type` has no `snapshot`/`deterministic` value**
  (the enum is `observation/conversion/driver/event/assumption/llm_explanation`
  — closed in `enums.SourceAuditType`, but the DB column is free text with no
  CHECK). The brief writer (P9) logs snapshot-derived margin figures as
  **`assumption`** — the closest existing bucket for a deterministic derived
  result — carrying the snapshot's own confidence label (so a Seeded/Normalized
  snapshot shows up honestly as such), with `snapshot_id` set. Real external
  events are `event` rows (with `source_url` + `event_confidence`); the LLM
  prose is one `llm_explanation` row. Phase 10's audit UI should read
  `source_type` + `confidence` together, not treat `assumption` as "guess." If
  a genuine `snapshot`/`derived_metric` type is ever wanted, adding it is a
  deliberate enum + code change, not a silent string.
- **The Excel tracker locks the file** — always check for a `~$...xlsx` lock
  file (or just ask the user to confirm it's closed) before trying to write
  to it with openpyxl. There's no graceful error, just a failure.
- **This machine's `python3` sometimes resolves to different environments**
  (anaconda vs. system) depending on how a shell was invoked — a library
  that's importable in one `python3` may not be in another. Verify imports
  work in-context rather than assuming a prior `pip install` covered the
  interpreter that will actually run.

## How to verify things work

```bash
# Full suite (hits the live DB, ~95s)
python3 -m pytest backend/tests -q

# Pure/no-DB subset only (<1s)
python3 -m pytest backend/tests -m "not db" -q

# Frontend build + typecheck
cd frontend && npm run build

# Frontend dev server (use the Preview tools, not raw npm run dev, when verifying UI changes)
# .claude/launch.json already has a "frontend" config wired up

# Regenerate frontend types after any schema change
./scripts/generate_types.sh

# Run the full ingestion pipeline manually
python3 -m backend.ingestion.run_all
```

After any DB-touching manual testing (processing an event, writing a test
snapshot), **clean up explicitly** — this project's discipline throughout
has been: verify against real behavior, then restore the DB to its honest
"nothing extra happened" state. Check row counts before and after.

## Immediate next steps

The core build is done. If picking this up fresh:

1. The DB is in its honest zero state for the processing tables — no briefs,
   consequence maps, or narratives persisted (all live verification was cleaned
   up). To bring the demo alive, follow `docs/DEMO_SCRIPT.md`'s "Generating a
   brief" snippet (process an event → narrate → `generate_brief(...)`), then
   clean up afterward.
2. Optional polish still open: capture the demo screenshots
   (`docs/screenshots/README.md`), and decide whether to enable the CI cron
   schedules (uncomment the `schedule:` blocks and add the repo secrets each
   workflow lists).
3. Keep the discipline that held for every phase: verify against real behavior,
   then restore the DB to its honest "nothing extra happened" state (check row
   counts before/after). Broad `where is_seed` deletes trip the auto-mode mass-
   delete guard — scope cleanups to the specific event id you processed.
