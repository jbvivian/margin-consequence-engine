// Display-only formatting. No calculation lives here — every value passed in
// is already a deterministic engine output (Guardrail 8: the UI displays,
// it never computes pivot distance, materiality, urgency, ROI, or posture).

type Numeric = number | string | null | undefined;

function toNumber(value: Numeric): number | null {
  if (value === null || value === undefined) return null;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : null;
}

export function formatUsdPerAcre(value: Numeric, opts: { signed?: boolean } = {}): string {
  const n = toNumber(value);
  if (n === null) return "—";
  const formatted = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    signDisplay: opts.signed ? "always" : "auto",
  }).format(n);
  return `${formatted}/acre`;
}

/**
 * normalized_impact is stored as an UNSIGNED magnitude — direction carries the
 * sign (backend/event_processor.py, backend/normalization.py; the H2 hardening
 * fix exists specifically so a signed value can never double-negate). Naively
 * passing the raw stored number to `{ signed: true }` would show "Down +$21.95"
 * — technically the stored number, but contradictory to read. This derives the
 * displayed sign from `direction`, honoring the same invariant the backend
 * enforces, regardless of the stored number's own sign.
 */
export function formatDirectedUsdPerAcre(
  magnitude: Numeric,
  direction: string | null | undefined
): string {
  const n = toNumber(magnitude);
  if (n === null) return "—";
  const magnitudeAbs = Math.abs(n);
  const signed = direction === "down" ? -magnitudeAbs : direction === "up" ? magnitudeAbs : 0;
  return formatUsdPerAcre(signed, { signed: true });
}

export function formatUsdPerBushel(value: Numeric, opts: { signed?: boolean } = {}): string {
  const n = toNumber(value);
  if (n === null) return "—";
  const formatted = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    signDisplay: opts.signed ? "always" : "auto",
  }).format(n);
  return `${formatted}/bu`;
}

export function formatPercent(value: Numeric, opts: { fractionDigits?: number } = {}): string {
  const n = toNumber(value);
  if (n === null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "percent",
    minimumFractionDigits: opts.fractionDigits ?? 1,
    maximumFractionDigits: opts.fractionDigits ?? 1,
    signDisplay: "auto",
  }).format(n);
}

export function formatRatio(value: Numeric): string {
  const n = toNumber(value);
  if (n === null) return "—";
  return n.toFixed(3);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(d);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(d);
}

/** Pivot distance carries directional meaning beyond its sign — spell it out. */
export function formatPivotDistance(value: Numeric, cropLabel: string): string {
  const n = toNumber(value);
  if (n === null) return "—";
  const dir = n < 0 ? "fall" : n > 0 ? "rise" : "move";
  return `${cropLabel} must ${dir} ${formatUsdPerBushel(Math.abs(n))} to reach crossover`;
}

export type UrgencyLevel = "High" | "Medium" | "Low" | "None" | null | undefined;

export const URGENCY_STYLES: Record<string, { label: string; className: string }> = {
  High: { label: "High", className: "bg-red-100 text-red-800 border-red-300" },
  Medium: { label: "Medium", className: "bg-amber-100 text-amber-800 border-amber-300" },
  Low: { label: "Low", className: "bg-slate-100 text-slate-700 border-slate-300" },
  None: { label: "None", className: "bg-slate-50 text-slate-400 border-slate-200" },
};

// Accepts the raw DB value (typed `string | null` by the generator — Supabase
// only emits literal unions for real Postgres enums, not text+CHECK columns)
// rather than the narrower UrgencyLevel, so callers never need an `as` cast.
export function urgencyStyle(level: string | null | undefined) {
  return URGENCY_STYLES[level ?? "None"] ?? URGENCY_STYLES.None;
}

export type RotationPostureValue =
  | "corn_favored"
  | "soy_favored"
  | "neutral"
  | "mixed"
  | null
  | undefined;

export const POSTURE_STYLES: Record<
  string,
  { label: string; className: string; cropSide: "corn" | "soy" | "neutral" }
> = {
  corn_favored: {
    label: "Corn favored",
    className: "bg-yellow-100 text-yellow-900 border-yellow-400",
    cropSide: "corn",
  },
  soy_favored: {
    label: "Soy favored",
    className: "bg-green-100 text-green-900 border-green-400",
    cropSide: "soy",
  },
  neutral: {
    label: "Neutral",
    className: "bg-slate-100 text-slate-700 border-slate-300",
    cropSide: "neutral",
  },
  mixed: {
    label: "Mixed",
    className: "bg-purple-100 text-purple-800 border-purple-300",
    cropSide: "neutral",
  },
};

// Same reasoning as urgencyStyle: accepts the raw `string | null` DB value.
export function postureStyle(value: string | null | undefined) {
  return POSTURE_STYLES[value ?? "neutral"] ?? POSTURE_STYLES.neutral;
}

/** Confidence labels — the exact 9 from ARCHITECTURE_GUARDRAILS.md §9. */
export const CONFIDENCE_STYLES: Record<string, string> = {
  "High confidence": "bg-emerald-100 text-emerald-800 border-emerald-300",
  "Medium confidence": "bg-blue-100 text-blue-800 border-blue-300",
  "Low confidence": "bg-slate-100 text-slate-600 border-slate-300",
  "Proxy data": "bg-orange-100 text-orange-800 border-orange-300",
  "Manual input": "bg-indigo-100 text-indigo-800 border-indigo-300",
  "Seeded demo data": "bg-fuchsia-100 text-fuchsia-800 border-fuchsia-300",
  "Confirmed observation": "bg-emerald-100 text-emerald-800 border-emerald-300",
  "Directional only": "bg-amber-100 text-amber-800 border-amber-300",
  "Normalized estimate": "bg-blue-100 text-blue-800 border-blue-300",
};

export function confidenceStyle(value: string | null | undefined): string {
  return CONFIDENCE_STYLES[value ?? ""] ?? "bg-slate-100 text-slate-600 border-slate-300";
}

/**
 * source_audit_trail.source_type — the provenance vocabulary (Guardrail §9).
 * The column is free text, but the writers only emit these values
 * (backend/enums.py SourceAuditType). `assumption` is the bucket the brief
 * writer uses for a deterministic snapshot-derived figure (there is no
 * `snapshot` source_type — see HANDOFF.md), so its label names that role. The
 * `nature` field is exactly what the demo must distinguish: real vs
 * deterministic vs LLM-generated (Guardrail §9).
 */
export const SOURCE_TYPE_META: Record<
  string,
  { label: string; className: string; nature: "real" | "deterministic" | "llm" }
> = {
  observation: { label: "Observation", className: "bg-emerald-100 text-emerald-800 border-emerald-300", nature: "real" },
  event: { label: "Event", className: "bg-sky-100 text-sky-800 border-sky-300", nature: "real" },
  conversion: { label: "Conversion", className: "bg-teal-100 text-teal-800 border-teal-300", nature: "deterministic" },
  driver: { label: "Driver", className: "bg-slate-100 text-slate-700 border-slate-300", nature: "deterministic" },
  assumption: { label: "Assumption / snapshot", className: "bg-violet-100 text-violet-800 border-violet-300", nature: "deterministic" },
  llm_explanation: { label: "LLM explanation", className: "bg-fuchsia-100 text-fuchsia-800 border-fuchsia-300", nature: "llm" },
};

export function sourceTypeMeta(value: string | null | undefined) {
  return (
    SOURCE_TYPE_META[value ?? ""] ?? {
      label: value ?? "—",
      className: "bg-slate-100 text-slate-600 border-slate-300",
      nature: "deterministic" as const,
    }
  );
}

export function formatDirection(value: string | null | undefined): string {
  switch (value) {
    case "up":
      return "↑ Up";
    case "down":
      return "↓ Down";
    case "neutral":
      return "→ Neutral";
    default:
      return "—";
  }
}
