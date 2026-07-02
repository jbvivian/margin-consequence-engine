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
| 8 | Narrative & RAG Layer | ⬜ Not started — **next** |
| 9 | Weekly Brief | ⬜ Not started |
| 10 | Demo Hardening | ⬜ Not started |

- **Repo:** [github.com/jbvivian/margin-consequence-engine](https://github.com/jbvivian/margin-consequence-engine) (private), all work merged to `main`. Each phase was built on its own branch (`phase-N-*`) and merged after review — those branches still exist on the remote if you need history, but `main` is current.
- **Tracker:** `~/Documents/Ag Signals/Master_devp_book_3.xlsx` (external to the repo — 6 sheets: Dashboard, Master Asset List, Build Phases, Claude Code Packages, Test Scenarios, Database Tables). **Close it in Excel before any script tries to write to it** — openpyxl can't write to a locked file, and there's no clean error, just a failure. 90/120 assets marked Done as of this handoff.
- **Tests:** 96/96 passing. `python3 -m pytest backend/tests -q` from repo root (~95s; hits the live hosted DB). `python3 -m pytest backend/tests -m "not db" -q` runs the 44 pure ones with no DB in under a second.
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

## What remains

- **Phase 8 — Narrative & RAG Layer** (`docs/BUILD_SEQUENCE.md` Phase 8;
  Package 8 in the tracker, target path `/backend/rag/`). The first LLM
  involvement anywhere in this system. Per the tracker's original asset
  breakdown: a consequence-map input schema for the LLM, a prompt template,
  `signal_processor.py` to generate the actual explanation, explicit
  handling of caveats/countervailing checks, and — critically — a mechanism
  that makes it structurally impossible for the LLM to overwrite the
  deterministic urgency/materiality/posture fields it's explaining. Verify
  the exact current asset list in the tracker before starting; don't rebuild
  from memory of an earlier session's read of it.
- **Phase 9 — Weekly Brief** (`/backend/rag/brief_generator.py`,
  `weekly_briefs` + `source_audit_trail` tables — both still at 0 rows).
  Built from structured data, not raw articles; the frontend already has
  `WeeklyBrief.tsx` and `/briefs/[id]` wired up and tested against the empty
  state, ready to receive real content.
- **Phase 10 — Demo Hardening.** Audit trail UI polish, data-quality badges,
  a seeded/live toggle, GitHub Actions (tests, scheduled ingestion, scheduled
  engine re-run), and `scripts/` (`reset_db.sh`, `seed_db.sh`,
  `run_engine_local.sh` — `generate_types.sh` already exists from Phase 5).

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
| `supabase/migrations/` | 14 migration files, numbered, apply in order |
| `supabase/seed/` | Seed SQL — re-runnable (`ON CONFLICT DO NOTHING` / delete-then-insert patterns) |
| `frontend/lib/queries.ts` | The *only* place the frontend talks to Supabase |
| `scripts/generate_types.sh` | Regenerate `frontend/types/database.ts` after any schema change — **run this after any new migration** |

## Environment & credentials

`.env` (repo root, gitignored) currently has: `DATABASE_URL`,
`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
`EIA_API_KEY`, `FRED_API_KEY`, `USDA_AMS_API_KEY` — all set and working.
**`ANTHROPIC_API_KEY` is empty** — needed before Phase 8 can do anything;
walk the user through getting one from
[console.anthropic.com](https://console.anthropic.com) the same slow,
one-step-at-a-time way the other keys were obtained (see "Gotchas" below —
don't skip straight to assuming a key works). `USDA_NASS_QUICKSTATS_API_KEY`
is also empty but nothing built so far needs it.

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

1. Open the tracker (`~/Documents/Ag Signals/Master_devp_book_3.xlsx`) and
   read Phase 8's actual current asset list on the **Master Asset List**
   sheet — don't rebuild it from memory of an earlier session.
2. Get `ANTHROPIC_API_KEY` into `.env` (walk the user through it slowly, one
   step at a time — that pattern has worked well throughout this project;
   don't rush credential setup).
3. Design the consequence-map → LLM input contract first, in light of
   Guardrail 2.11 specifically: the LLM receives structured inputs (source
   event, driver classification, crop-specific impact vectors, normalized
   impacts, deterministic gates, countervailing checks, evidence, caveats)
   and outputs plain-English explanation only. Build the mechanism that
   makes it structurally impossible for generated text to be mistaken for —
   or fed back into — a deterministic field, before writing the prompt
   itself.
4. Test against a real fixture end-to-end (e.g. run `nitrogen_shock` through
   the full pipeline including the new narrative step) before considering
   any piece "done," the same way every prior phase was verified against
   real processed output, not just unit-level correctness.
