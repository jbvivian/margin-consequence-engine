import { formatPivotDistance, formatUsdPerBushel } from "@/lib/formatters";

interface PivotIndicatorProps {
  cornPivotDistance: number | string | null;
  soyPivotDistance: number | string | null;
}

function toNumber(v: number | string | null): number | null {
  if (v === null) return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

/** Visualizes the two pivot distances the engine already computed
 * (backend/engine.py compute_rotation — Guardrail 8: this component performs
 * no calculation of its own). The bar widths are a purely cosmetic scale
 * between the two |pivot| magnitudes, not a new derived metric — nothing here
 * is stored, and nothing here decides urgency or posture. */
export function PivotIndicator({ cornPivotDistance, soyPivotDistance }: PivotIndicatorProps) {
  const corn = toNumber(cornPivotDistance);
  const soy = toNumber(soyPivotDistance);
  const maxAbs = Math.max(Math.abs(corn ?? 0), Math.abs(soy ?? 0), 0.01);
  const cornWidth = corn === null ? 0 : (Math.abs(corn) / maxAbs) * 100;
  const soyWidth = soy === null ? 0 : (Math.abs(soy) / maxAbs) * 100;

  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-sm font-semibold text-slate-600">
        Pivot distance — price move to flip crossover
      </h3>

      <PivotRow label="Corn" value={corn} widthPct={cornWidth} barClassName="bg-yellow-400" />
      <PivotRow label="Soybeans" value={soy} widthPct={soyWidth} barClassName="bg-green-500" />

      <p className="text-xs text-slate-400">
        Signed: a crop must fall in price if its pivot distance is negative, rise if positive.
        Neither figure is final until both crops&apos; returns are computed together.
      </p>
    </div>
  );
}

function PivotRow({
  label,
  value,
  widthPct,
  barClassName,
}: {
  label: string;
  value: number | null;
  widthPct: number;
  barClassName: string;
}) {
  return (
    <div>
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-slate-700">{label}</span>
        <span className="text-slate-600">{value === null ? "—" : formatUsdPerBushel(value, { signed: true })}</span>
      </div>
      <div className="mt-1 h-2 w-full rounded-full bg-slate-100">
        <div
          className={`h-2 rounded-full ${barClassName}`}
          style={{ width: `${Math.max(widthPct, value === null ? 0 : 4)}%` }}
        />
      </div>
      {value !== null && (
        <p className="mt-0.5 text-xs text-slate-400">{formatPivotDistance(value, label)}</p>
      )}
    </div>
  );
}
