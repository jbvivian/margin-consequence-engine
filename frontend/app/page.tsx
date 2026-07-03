import Link from "next/link";
import { DataQualityLegend } from "@/components/DataQualityLegend";
import { DriverPressureBoard } from "@/components/DriverPressureBoard";
import { MarginMap } from "@/components/MarginMap";
import { ScenarioBadge } from "@/components/ScenarioBadge";
import { formatDate } from "@/lib/formatters";
import { getLatestRotationOverview, getRecentEventsWithVectors, getRecentWeeklyBriefs } from "@/lib/queries";

export default async function OverviewPage() {
  const [overview, events, briefs] = await Promise.all([
    getLatestRotationOverview(),
    getRecentEventsWithVectors(),
    getRecentWeeklyBriefs(5),
  ]);

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Rotation Overview</h1>
        <p className="mt-1 text-sm text-slate-500">
          50/50 corn/soybean rotation, central Illinois high-productivity farmland.
        </p>
        {overview && (
          <div className="mt-3">
            <ScenarioBadge corn={overview.corn} soy={overview.soy} />
          </div>
        )}
      </div>

      <DataQualityLegend />

      {overview ? (
        <MarginMap corn={overview.corn} soy={overview.soy} rotation={overview.rotation} />
      ) : (
        <div className="rounded-lg border border-dashed border-slate-200 bg-white p-6 text-sm text-slate-400">
          No rotation snapshot found. Run the deterministic engine
          (<code className="rounded bg-slate-100 px-1">backend/snapshot_writer.py</code>) to
          produce one.
        </div>
      )}

      <DriverPressureBoard events={events} />

      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">Weekly Briefs</h2>
        {briefs.length === 0 ? (
          <p className="rounded-md border border-dashed border-slate-200 p-4 text-sm text-slate-400">
            No weekly briefs generated yet. The brief generator lands in Phase 9 of the build
            sequence.
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {briefs.map((b) => (
              <li key={b.id} className="py-2">
                <Link href={`/briefs/${b.id}`} className="text-sm text-blue-600 hover:underline">
                  Week of {formatDate(b.week_start)}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
