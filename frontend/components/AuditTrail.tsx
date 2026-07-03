import { confidenceStyle, formatDateTime, sourceTypeMeta } from "@/lib/formatters";
import type { SourceAuditTrail } from "@/lib/types";

interface AuditTrailProps {
  entries: SourceAuditTrail[];
  /** Heading is optional so this can nest inside a card that already has one. */
  title?: string;
}

/** Source, assumption, and confidence trace (Guardrail §9): the demo must be
 * able to see, for any generated result, which real observations/events,
 * deterministic assumptions, and LLM steps produced it — each with its own
 * confidence label. Every field shown is a stored source_audit_trail row;
 * nothing is computed here. */
export function AuditTrail({ entries, title = "Source audit trail" }: AuditTrailProps) {
  return (
    <section className="mt-5 border-t border-slate-100 pt-4">
      <h2 className="text-sm font-semibold text-slate-600">{title}</h2>
      {entries.length === 0 ? (
        <p className="mt-2 text-sm text-slate-400">No audit trail entries recorded.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {entries.map((entry) => {
            const meta = sourceTypeMeta(entry.source_type);
            return (
              <li
                key={entry.id}
                className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-600"
              >
                <span
                  className={`shrink-0 rounded border px-2 py-0.5 font-medium ${meta.className}`}
                  title={`${meta.nature} source`}
                >
                  {meta.label}
                </span>
                {entry.used_for && <span className="text-slate-700">{entry.used_for}</span>}
                {entry.confidence && (
                  <span
                    className={`shrink-0 rounded border px-1.5 py-0.5 font-medium ${confidenceStyle(entry.confidence)}`}
                  >
                    {entry.confidence}
                  </span>
                )}
                {entry.source_url && (
                  <a
                    href={entry.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 text-blue-600 hover:underline"
                  >
                    source ↗
                  </a>
                )}
                <span className="ml-auto shrink-0 text-slate-300">
                  {formatDateTime(entry.created_at)}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
