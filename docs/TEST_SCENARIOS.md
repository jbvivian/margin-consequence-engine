# Test Scenarios

Seven scenario fixtures the deterministic engine must produce correct, expected behavior for (Phase 4 — Unit & Scenario Tests). Each fixture is a shared source event; the expected corn and soy impacts must arise from **one** event split into crop-specific impact vectors per Guardrail 2.7, never two independently generated narratives.

| Fixture | Scenario type | Driver category | Expected corn impact | Expected soy impact | Rotation effect | Urgency gate |
|---|---|---|---|---|---|---|
| `nitrogen_shock.json` | Fertilizer shock | Input cost | Margin ↓ (high N demand) | Margin ~ neutral (soybeans fix their own N) | Soy favored (corn bears nearly all N cost) | High if >$20/acre impact |
| `diesel_spike.json` | Fuel shock | Input cost | Margin ↓ (drying, tillage) | Margin ↓ (similar) | Neutral (symmetric impact) | High if >$10/acre impact |
| `strong_jobs_report.json` | Interest rate | Capital cost | Margin ↓ (operating capital cost ↑) | Margin ↓ (similar) | Neutral (symmetric) | Medium (lagged effect) |
| `river_disruption.json` | Basis/logistics | Output price | Margin ↓ (basis widens) | Margin ↓ (basis widens more for exports) | Corn slightly favored (domestic ethanol) | High if >$0.15/bu basis move |
| `soybean_trade_shock.json` | Trade/export | Output price | Margin neutral | Margin ↓↓ (export demand hit) | Corn favored (soy relative disadvantage) | High (immediate price impact) |
| `ethanol_demand_weakness.json` | Corn demand | Output price | Margin ↓↓ (ethanol demand down) | Margin neutral | Soy favored (corn relative disadvantage) | High if >$0.10/bu implied price |
| `july_drought_risk.json` | Weather/yield | Production risk | Yield risk ↑ (pollination stage) | Yield risk ↑ (pod fill stage) | Depends on timing and severity | High during critical growth stages |

Fixture files live at `/backend/fixtures/<name>.json`.

## Why nitrogen_shock is corrected from an earlier draft

Soybeans are a legume and fix their own nitrogen — they receive little to no nitrogen fertilizer in practice. An earlier draft of this fixture had soy margin moving down on a nitrogen shock, which would have trained the engine to claim a soybean cost impact that doesn't exist agronomically. The corrected expectation (soy ~neutral, corn bears nearly all the cost, soy favored on rotation) is the one to build and test against.

## v1 deterministic interpretation (river_disruption & july_drought_risk)

The scenario table above describes the *full* economic story; two rows resolve
to a narrower, honest **v1 deterministic** output, and the fixtures encode that
narrower output deliberately. Stated here so the docs and the fixtures agree
(the table describes intent; this is what v1 actually computes):

- **`river_disruption`** — the table's "corn slightly favored (domestic
  ethanol)" is a narrative nuance that requires exposed/unsold-bushel data v1
  does not have. In v1 there is **no basis→$/acre conversion** (basis impact
  depends on marketing position), so both crops are **directional-only** and
  the **margin map does not move** (Guardrail 2.6). The confirmed basis move
  still fires the urgency price gate (>$0.15/bu ⇒ High). Rotation effect:
  **no_change** in v1.
- **`july_drought_risk`** — the table notes both crops have yield risk, with
  soybeans at pod fill. v1 has no defensible per-event yield conversion, so
  both crops are **directional-only** (no dollar figures). The timing gate is
  **data-driven** (`crop_critical_stages`): a July event is inside corn's
  critical stage (pollination) ⇒ **corn High**, but soybean pod fill is
  August ⇒ **soy Low** in July. Rotation effect: **no_change** in v1.

Implementing the fuller table behavior (basis exposure logic, multi-month
stage windows) is a later-phase enhancement, not a v1 gap.

## What "passing" means for each fixture

A fixture passes when:
1. Exactly one `source_event` and one `event_driver_impacts` record are created — not two.
2. Two distinct `crop_driver_impact_vectors` are produced (one per crop) from that single event.
3. The direction and rough magnitude of each crop's impact matches the table above.
4. The rotation effect (which crop is favored, or neutral) matches the table above.
5. The urgency gate fires only when the stated dollar/price threshold is crossed — not based on the fixture's narrative content.
6. No fixture produces a dollar-precision impact without a valid conversion record; where the underlying signal can't be defensibly normalized, the expected output is Directional Pressure Only, not an invented number.

## Where the thresholds live

The dollar/price thresholds in the Urgency Gate column above (e.g., `>$20/acre`, `>$10/acre`, `>$0.15/bu`) are **not hardcoded in `materiality.py`**. They are seeded into `driver_metadata` (per-driver `materiality_threshold`) and read at runtime, consistent with the "no hardcoded thresholds" principle in `ARCHITECTURE_GUARDRAILS.md` (see also the `rotation_thresholds` table for posture/pivot references). Changing a gate means updating seed data, not code — and the tests assert the gate fires off the seeded threshold, not off a literal in the engine.
