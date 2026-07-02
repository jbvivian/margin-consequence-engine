import {
  confidenceStyle,
  formatDateTime,
  formatPercent,
  formatUsdPerAcre,
  urgencyStyle,
} from "@/lib/formatters";
import { PivotIndicator } from "./PivotIndicator";
import { RotationPostureBadge } from "./RotationPostureBadge";
import type { CropMarginSnapshot, RotationMarginSnapshot } from "@/lib/types";

interface MarginMapProps {
  corn: CropMarginSnapshot;
  soy: CropMarginSnapshot;
  rotation: RotationMarginSnapshot;
}

interface Row {
  label: string;
  render: (s: CropMarginSnapshot) => React.ReactNode;
  headline?: boolean;
}

const ROWS: Row[] = [
  { label: "Expected yield", render: (s) => (s.expected_yield ? `${s.expected_yield} bu/acre` : "—") },
  { label: "Smoothed price", render: (s) => (s.smoothed_price ? `$${s.smoothed_price}/bu` : "—") },
  { label: "Expected revenue", render: (s) => formatUsdPerAcre(s.expected_revenue_per_acre) },
  { label: "Operating cost", render: (s) => formatUsdPerAcre(s.operating_cost_per_acre) },
  { label: "Total cost", render: (s) => formatUsdPerAcre(s.total_cost_per_acre) },
  {
    label: "Expected return",
    render: (s) => formatUsdPerAcre(s.expected_return_per_acre, { signed: true }),
    headline: true,
  },
  { label: "Margin buffer", render: (s) => formatUsdPerAcre(s.margin_buffer) },
  { label: "Return on operating capital", render: (s) => formatPercent(s.return_on_operating_capital) },
];

/** The Rotation Margin Map — corn and soy ALWAYS shown side by side
 * (Guardrail 2.2: the distinctive value is the changing relative posture
 * between the two crops, never one crop in isolation). Every value here is a
 * deterministic snapshot field; this component computes nothing. */
export function MarginMap({ corn, soy, rotation }: MarginMapProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-900">Rotation Margin Map</h2>
        <span className="text-xs text-slate-400">
          calculated {formatDateTime(rotation.calculated_at)}
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-slate-500">
              <th className="py-2 pr-2 font-medium sm:pr-4">Metric</th>
              <th className="py-2 px-2 font-medium text-yellow-700 sm:px-4">Corn</th>
              <th className="py-2 pl-2 font-medium text-green-700 sm:pl-4">Soybeans</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.label} className="border-b border-slate-100 last:border-0">
                <td className="py-2 pr-2 text-slate-500 sm:pr-4">{row.label}</td>
                <td
                  className={`py-2 px-2 sm:px-4 ${row.headline ? "font-semibold text-slate-900" : "text-slate-700"}`}
                >
                  {row.render(corn)}
                </td>
                <td
                  className={`py-2 pl-2 sm:pl-4 ${row.headline ? "font-semibold text-slate-900" : "text-slate-700"}`}
                >
                  {row.render(soy)}
                </td>
              </tr>
            ))}
            <tr>
              <td className="py-2 pr-2 text-slate-500 sm:pr-4">Urgency</td>
              <td className="py-2 px-2 sm:px-4">
                <UrgencyChip value={corn.urgency_status} />
              </td>
              <td className="py-2 pl-2 sm:pl-4">
                <UrgencyChip value={soy.urgency_status} />
              </td>
            </tr>
            <tr>
              <td className="py-2 pr-2 text-slate-500 sm:pr-4">Confidence</td>
              <td className="py-2 px-2 sm:px-4">
                <ConfidenceChip value={corn.confidence} />
              </td>
              <td className="py-2 pl-2 sm:pl-4">
                <ConfidenceChip value={soy.confidence} />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="mt-6 grid gap-6 border-t border-slate-100 pt-6 md:grid-cols-2">
        <RotationPostureBadge
          posture={rotation.rotation_posture}
          riskAdjustedPosture={rotation.risk_adjusted_rotation_posture}
          soyCornPriceRatio={rotation.soy_corn_price_ratio}
          ratioDivergenceFlag={rotation.ratio_divergence_flag}
        />
        <PivotIndicator
          cornPivotDistance={corn.pivot_distance}
          soyPivotDistance={soy.pivot_distance}
        />
      </div>
    </div>
  );
}

function UrgencyChip({ value }: { value: string | null }) {
  const style = urgencyStyle(value);
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${style.className}`}>
      {style.label}
    </span>
  );
}

function ConfidenceChip({ value }: { value: string | null }) {
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(value)}`}>
      {value ?? "—"}
    </span>
  );
}
