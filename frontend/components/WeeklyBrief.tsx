import { confidenceStyle, formatDate, formatDateTime } from "@/lib/formatters";
import type { SourceAuditTrail, WeeklyBrief as WeeklyBriefRow } from "@/lib/types";

interface WeeklyBriefProps {
  brief: WeeklyBriefRow;
  auditTrail: SourceAuditTrail[];
}

/** Renders a generated weekly brief (Phase 9: built from structured data, not
 * raw articles). Every section is optional — a brief may exist with only
 * some sections populated depending on build progress, and that is shown
 * honestly rather than papered over. */
export function WeeklyBrief({ brief, auditTrail }: WeeklyBriefProps) {
  const topSignals = (brief.top_signals as unknown[] | null) ?? [];

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-1 flex items-start justify-between gap-4">
        <h1 className="text-xl font-semibold text-slate-900">
          Weekly Brief — week of {formatDate(brief.week_start)}
        </h1>
        <span className={`shrink-0 rounded border px-2 py-0.5 text-xs font-medium ${confidenceStyle(brief.confidence)}`}>
          {brief.confidence}
        </span>
      </div>
      <p className="text-xs text-slate-400">generated {formatDateTime(brief.generated_at)}</p>

      <Section title="Executive summary" content={brief.executive_summary} />
      <Section title="Corn" content={brief.corn_section} />
      <Section title="Soybeans" content={brief.soy_section} />
      <Section title="Rotation posture" content={brief.rotation_section} />

      {topSignals.length > 0 && (
        <section className="mt-5 border-t border-slate-100 pt-4">
          <h2 className="text-sm font-semibold text-slate-600">Top signals</h2>
          <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-slate-700">
            {topSignals.map((s, i) => (
              <li key={i}>{typeof s === "string" ? s : JSON.stringify(s)}</li>
            ))}
          </ul>
        </section>
      )}

      <Section title="Countervailing signals" content={brief.countervailing_section} />
      <Section title="Watch next week" content={brief.watch_next_section} />

      <section className="mt-5 border-t border-slate-100 pt-4">
        <h2 className="text-sm font-semibold text-slate-600">Source audit trail</h2>
        {auditTrail.length === 0 ? (
          <p className="mt-2 text-sm text-slate-400">No audit trail entries recorded.</p>
        ) : (
          <ul className="mt-2 space-y-1 text-xs text-slate-500">
            {auditTrail.map((a) => (
              <li key={a.id}>
                <span className="font-medium">{a.source_type}</span>
                {a.used_for ? ` — ${a.used_for}` : ""}
                {a.confidence ? ` (${a.confidence})` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Section({ title, content }: { title: string; content: string | null }) {
  return (
    <section className="mt-5 border-t border-slate-100 pt-4">
      <h2 className="text-sm font-semibold text-slate-600">{title}</h2>
      {content ? (
        <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{content}</p>
      ) : (
        <p className="mt-2 text-sm text-slate-400">Not yet generated.</p>
      )}
    </section>
  );
}
