import { confidenceStyle } from "@/lib/formatters";

/** Data-quality key (Guardrail §9): the demo must clearly distinguish real,
 * seeded, manual, proxy, LLM-generated, and deterministic figures. The chips
 * elsewhere in the UI carry these exact labels; this legend explains them in
 * one place so a viewer can decode any badge they see. Static reference — the
 * nine labels are the canonical set from ARCHITECTURE_GUARDRAILS.md §9. */
const NATURE_GROUPS: { heading: string; labels: string[] }[] = [
  { heading: "Real data", labels: ["Confirmed observation", "High confidence", "Medium confidence", "Low confidence"] },
  { heading: "Deterministic / modeled", labels: ["Normalized estimate", "Directional only", "Proxy data"] },
  { heading: "Entered / seeded", labels: ["Manual input", "Seeded demo data"] },
];

export function DataQualityLegend() {
  return (
    <details className="rounded-lg border border-slate-200 bg-white p-4 text-sm shadow-sm">
      <summary className="cursor-pointer font-semibold text-slate-700">
        Data-quality key
        <span className="ml-2 font-normal text-slate-400">
          what the confidence and source labels mean
        </span>
      </summary>
      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        {NATURE_GROUPS.map((group) => (
          <div key={group.heading}>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
              {group.heading}
            </p>
            <ul className="flex flex-wrap gap-1.5">
              {group.labels.map((label) => (
                <li key={label}>
                  <span className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(label)}`}>
                    {label}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="mt-4 text-xs text-slate-400">
        Every figure in the app carries one of these labels. Deterministic values are computed by
        the engine before any LLM is involved; LLM text only ever explains a value it was given, it
        never produces one.
      </p>
    </details>
  );
}
