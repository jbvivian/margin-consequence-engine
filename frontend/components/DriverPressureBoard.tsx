import Link from "next/link";
import { confidenceStyle, formatDate, formatDirectedUsdPerAcre, formatDirection } from "@/lib/formatters";
import type { CropDriverImpactVector, EventWithVectors } from "@/lib/types";

interface DriverPressureBoardProps {
  events: EventWithVectors[];
}

/** One row per SHARED source event, with both crops' impact vectors shown
 * together — never as two separate narratives from the same event
 * (Guardrail 2.7). An event with no vectors yet is shown honestly as
 * "not yet processed" rather than hidden or faked. */
export function DriverPressureBoard({ events }: DriverPressureBoardProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold text-slate-900">Driver Pressure Board</h2>

      {events.length === 0 ? (
        <EmptyState />
      ) : (
        <ul className="divide-y divide-slate-100">
          {events.map((item) => (
            <li key={item.event.id} className="py-3">
              <Link
                href={`/signals/${item.event.id}`}
                className="flex flex-col gap-2 rounded-md p-2 -m-2 transition hover:bg-slate-50 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate font-medium text-slate-900">{item.event.headline}</p>
                    {item.event.is_seed && <SeedBadge />}
                  </div>
                  <p className="text-xs text-slate-400">
                    {formatDate(item.event.event_date)}
                    {item.driver ? ` · ${item.driver.name}` : ""}
                  </p>
                </div>

                {item.vectors.length === 0 ? (
                  <span className="shrink-0 text-xs text-slate-400">Not yet processed</span>
                ) : (
                  <div className="flex shrink-0 gap-2">
                    {item.vectors.map((v) => (
                      <VectorChip key={v.id} vector={v} />
                    ))}
                  </div>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function VectorChip({ vector }: { vector: CropDriverImpactVector }) {
  // Note: crop_driver_impact_vectors has no urgency_status column — urgency is
  // assessed transiently during event processing and persisted only at the
  // crop_margin_snapshot level (rotation/date-scoped), not per-vector. This
  // chip shows the two fields the vector actually carries: direction/impact
  // and confidence.
  return (
    <div className={`rounded border px-2 py-1 text-xs ${confidenceStyle(vector.confidence)}`}>
      <div className="font-medium">
        {formatDirection(vector.direction)}
        {vector.normalized_impact !== null && (
          <span className="ml-1">{formatDirectedUsdPerAcre(vector.normalized_impact, vector.direction)}</span>
        )}
      </div>
      {vector.is_directional_only && <div className="opacity-70">directional only</div>}
    </div>
  );
}

function SeedBadge() {
  return (
    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${confidenceStyle("Seeded demo data")}`}>
      seeded demo data
    </span>
  );
}

function EmptyState() {
  return (
    <p className="rounded-md border border-dashed border-slate-200 p-4 text-sm text-slate-400">
      No source events processed yet. Shared-event processing lands in Phase 6/7 of the build
      sequence — this board will populate once ingestion and event processing are wired up.
    </p>
  );
}
