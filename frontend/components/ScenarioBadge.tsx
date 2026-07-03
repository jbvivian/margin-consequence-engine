import { confidenceStyle } from "@/lib/formatters";
import type { CropMarginSnapshot } from "@/lib/types";

/**
 * Provenance indicator (P10-04, "indicator only" scope): states plainly what
 * kind of data the overview is showing, rather than switching datasets. The
 * label is the WEAKEST (most honest) confidence across the two crop snapshots —
 * the same rule the weekly brief uses — so a viewer is never left thinking a
 * seeded/modeled figure is a live market reading. Derived from stored snapshot
 * fields; nothing is computed here.
 */
const STRENGTH: Record<string, number> = {
  "High confidence": 8,
  "Confirmed observation": 8,
  "Medium confidence": 6,
  "Normalized estimate": 5,
  "Proxy data": 4,
  "Manual input": 4,
  "Low confidence": 3,
  "Directional only": 2,
  "Seeded demo data": 1,
};

const CAPTION: Record<string, string> = {
  "Seeded demo data": "seeded demo figures — not live market data",
  "Normalized estimate": "modeled from seeded ledgers and ingested prices — not a live feed",
  "Proxy data": "proxy figures standing in for unavailable direct data",
  "Manual input": "manually entered figures",
  "Confirmed observation": "backed by confirmed real observations",
  "High confidence": "backed by real, high-confidence data",
};

function weakest(labels: (string | null)[]): string {
  const present = labels.filter((l): l is string => !!l);
  if (present.length === 0) return "Seeded demo data";
  return present.reduce((a, b) => ((STRENGTH[a] ?? 1) <= (STRENGTH[b] ?? 1) ? a : b));
}

export function ScenarioBadge({ corn, soy }: { corn: CropMarginSnapshot; soy: CropMarginSnapshot }) {
  const label = weakest([corn.confidence, soy.confidence]);
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
      <span className="font-medium text-slate-600">Dataset:</span>
      <span className={`rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(label)}`}>
        {label}
      </span>
      <span className="text-xs text-slate-400">{CAPTION[label] ?? ""}</span>
    </div>
  );
}
