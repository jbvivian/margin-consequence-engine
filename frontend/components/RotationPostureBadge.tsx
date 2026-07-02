import { formatRatio, postureStyle } from "@/lib/formatters";

interface RotationPostureBadgeProps {
  posture: string | null;
  riskAdjustedPosture: string | null;
  soyCornPriceRatio: number | string | null;
  ratioDivergenceFlag: boolean | null;
}

/** Displays the deterministic rotation posture (Guardrail 2.10: computed by
 * the engine, never here) plus the risk-adjusted majority-vote breakdown.
 * The soy:corn ratio is rendered SUBORDINATE — smaller, muted, clearly
 * labeled "reference only" — per ARCHITECTURE_GUARDRAILS.md Ledger Math:
 * "Never co-equal with the return/ROI posture." */
export function RotationPostureBadge({
  posture,
  riskAdjustedPosture,
  soyCornPriceRatio,
  ratioDivergenceFlag,
}: RotationPostureBadgeProps) {
  const style = postureStyle(posture);

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        <span
          className={`inline-flex items-center rounded-full border px-3 py-1 text-sm font-semibold ${style.className}`}
        >
          {style.label}
        </span>
        <span className="text-xs text-slate-500">rotation posture</span>
      </div>

      {riskAdjustedPosture && (
        <p className="text-sm text-slate-700">
          <span className="font-medium">Risk-adjusted:</span> {riskAdjustedPosture}
        </p>
      )}

      {/* Subordinate reference — deliberately de-emphasized. */}
      <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
        <span>soy:corn price ratio {formatRatio(soyCornPriceRatio)} (reference only)</span>
        {ratioDivergenceFlag && (
          <span
            className="rounded border border-orange-300 bg-orange-50 px-1.5 py-0.5 text-orange-700"
            title="The price-ratio signal disagrees with the cost-aware posture — diagnostic, not decisional. Indicates a cost-side driver (not price) is moving the rotation."
          >
            ratio diverges from posture
          </span>
        )}
      </div>
    </div>
  );
}
