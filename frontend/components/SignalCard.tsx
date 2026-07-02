import {
  confidenceStyle,
  formatDate,
  formatDirectedUsdPerAcre,
  formatDirection,
} from "@/lib/formatters";
import type { SignalDetail } from "@/lib/queries";

interface SignalCardProps {
  detail: SignalDetail;
  cropCodeById: Map<string, string>;
}

/** The full audit trail for ONE source event (Guardrail 9: source, assumption,
 * and confidence trace). Shows the single event->driver impact record (never
 * two — Guardrail 2.7) and both crop-specific vectors split from it, plus the
 * driver's seeded countervailing checks. Everything here is a stored,
 * deterministic record; nothing is computed in this component. */
export function SignalCard({ detail, cropCodeById }: SignalCardProps) {
  const { event, impact, driver, vectors, driverMetadata } = detail;
  const countervailing = (driverMetadata?.countervailing_checks as unknown[] | null) ?? [];

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-1 flex items-start justify-between gap-4">
        <h1 className="text-xl font-semibold text-slate-900">{event.headline}</h1>
        {event.is_seed && (
          <span className={`shrink-0 rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle("Seeded demo data")}`}>
            seeded demo data
          </span>
        )}
      </div>
      <p className="text-sm text-slate-500">
        {formatDate(event.event_date)} · {event.event_type}
        {driver ? ` · driver: ${driver.name}` : ""}
      </p>
      {event.description && <p className="mt-3 text-sm text-slate-700">{event.description}</p>}
      {event.source_url && (
        <a
          href={event.source_url}
          target="_blank"
          rel="noreferrer"
          className="mt-2 inline-block text-sm text-blue-600 hover:underline"
        >
          Source
        </a>
      )}

      <div className="mt-4 flex flex-wrap gap-2 text-xs">
        <span className={`rounded border px-2 py-0.5 font-medium ${confidenceStyle(event.confidence)}`}>
          event confidence: {event.confidence}
        </span>
      </div>

      <section className="mt-6 border-t border-slate-100 pt-4">
        <h2 className="text-sm font-semibold text-slate-600">
          Event → driver impact (processed once — Guardrail 2.7)
        </h2>
        {!impact ? (
          <p className="mt-2 rounded-md border border-dashed border-slate-200 p-3 text-sm text-slate-400">
            Not yet processed. This event has no event_driver_impacts record — shared-event
            processing (Phase 6/7) has not run for it.
          </p>
        ) : (
          <div className="mt-2 flex flex-wrap gap-4 text-sm text-slate-700">
            <span>{formatDirection(impact.direction)}</span>
            {impact.magnitude !== null && (
              <span>
                magnitude {impact.magnitude} {impact.magnitude_unit}
              </span>
            )}
            {impact.is_directional_only && (
              <span className="text-amber-700">directional pressure only</span>
            )}
            <span className={`rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(impact.confidence)}`}>
              {impact.confidence}
            </span>
          </div>
        )}
      </section>

      <section className="mt-6 border-t border-slate-100 pt-4">
        <h2 className="text-sm font-semibold text-slate-600">
          Crop-specific impact vectors ({vectors.length}/2)
        </h2>
        {vectors.length === 0 ? (
          <p className="mt-2 text-sm text-slate-400">No vectors yet.</p>
        ) : (
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            {vectors.map((v) => (
              <div key={v.id} className="rounded-md border border-slate-200 p-3">
                <p className="text-sm font-medium text-slate-900">
                  {cropCodeById.get(v.crop_id) ?? "Crop"}
                </p>
                <p className="mt-1 text-sm text-slate-700">
                  {formatDirection(v.direction)}
                  {v.normalized_impact !== null && (
                    <span className="ml-1 font-medium">
                      {formatDirectedUsdPerAcre(v.normalized_impact, v.direction)}
                    </span>
                  )}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {v.is_directional_only ? "Directional pressure only — " : ""}
                  {v.conversion_multiplier_id
                    ? "backed by a conversion record"
                    : "no conversion record"}
                </p>
                <span
                  className={`mt-2 inline-block rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(v.confidence)}`}
                >
                  {v.confidence}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="mt-6 border-t border-slate-100 pt-4">
        <h2 className="text-sm font-semibold text-slate-600">
          Countervailing checks (Guardrail §7)
        </h2>
        {countervailing.length === 0 ? (
          <p className="mt-2 text-sm text-slate-400">No countervailing checks seeded for this driver.</p>
        ) : (
          <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-slate-700">
            {countervailing.map((check, i) => (
              <li key={i}>
                {String(check)}{" "}
                <span className="text-xs text-slate-400">(unevaluated — no live ingestion yet)</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
