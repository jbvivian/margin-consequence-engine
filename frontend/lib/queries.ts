// The ONLY place the frontend talks to Supabase. Every query here reads a
// finished, deterministic record — never raw observations reinterpreted, and
// never a client-side recomputation of margin math (Guardrail 8). Queries are
// written as explicit, sequential fetches rather than PostgREST's implicit
// relationship embedding: slower to type, easier to audit, which matches the
// project's own bias toward explicit, traceable data paths.

import { supabase } from "./supabaseClient";
import type {
  Crop,
  CropDriverImpactVector,
  CropMarginSnapshot,
  Driver,
  DriverMetadata,
  EventDriverImpact,
  EventWithVectors,
  RotationMarginSnapshot,
  SourceAuditTrail,
  WeeklyBrief,
} from "./types";

export interface RotationOverview {
  rotation: RotationMarginSnapshot;
  corn: CropMarginSnapshot;
  soy: CropMarginSnapshot;
}

/** The latest rotation snapshot, plus the two crop snapshots from that SAME
 * calculation run (same rotation_id + snapshot_date) — never mixing a corn
 * reading from one run with a soy reading from another. */
export async function getLatestRotationOverview(): Promise<RotationOverview | null> {
  const { data: rotationRows, error: rotationError } = await supabase
    .from("rotation_margin_snapshots")
    .select("*")
    .order("snapshot_date", { ascending: false })
    .limit(1);

  if (rotationError) throw rotationError;
  const rotation = rotationRows?.[0];
  if (!rotation) return null;

  const { data: cropRows, error: cropError } = await supabase
    .from("crop_margin_snapshots")
    .select("*, crops!inner(code)")
    .eq("rotation_id", rotation.rotation_id)
    .eq("snapshot_date", rotation.snapshot_date);

  if (cropError) throw cropError;

  type Row = CropMarginSnapshot & { crops: { code: string } };
  const rows = (cropRows ?? []) as Row[];
  const corn = rows.find((r) => r.crops?.code === "CORN");
  const soy = rows.find((r) => r.crops?.code === "SOY");
  if (!corn || !soy) return null;

  return { rotation, corn, soy };
}

/** Recent source events with whatever processing exists so far (0, 1, or 2
 * vectors — Guardrail 2.7 permits at most one impact record per driver, and
 * both crops always get a vector once processed). An event with no impact yet
 * is a legitimate, honestly-displayed state (Phase 6/7 hasn't run for it). */
export async function getRecentEventsWithVectors(limit = 20): Promise<EventWithVectors[]> {
  const { data: events, error: eventsError } = await supabase
    .from("source_events")
    .select("*")
    .order("event_date", { ascending: false })
    .limit(limit);
  if (eventsError) throw eventsError;
  if (!events?.length) return [];

  const eventIds = events.map((e) => e.id);
  const driverIds = [...new Set(events.map((e) => e.driver_id).filter(Boolean))] as string[];

  const [{ data: impacts, error: impactsError }, { data: vectors, error: vectorsError }, { data: drivers, error: driversError }] =
    await Promise.all([
      supabase.from("event_driver_impacts").select("*").in("event_id", eventIds),
      supabase.from("crop_driver_impact_vectors").select("*").in("event_id", eventIds),
      driverIds.length
        ? supabase.from("drivers").select("*").in("id", driverIds)
        : Promise.resolve({ data: [] as Driver[], error: null }),
    ]);
  if (impactsError) throw impactsError;
  if (vectorsError) throw vectorsError;
  if (driversError) throw driversError;

  const driverById = new Map((drivers ?? []).map((d) => [d.id, d]));
  const impactByEvent = new Map((impacts ?? []).map((i) => [i.event_id, i]));
  const vectorsByEvent = new Map<string, CropDriverImpactVector[]>();
  for (const v of vectors ?? []) {
    const list = vectorsByEvent.get(v.event_id) ?? [];
    list.push(v);
    vectorsByEvent.set(v.event_id, list);
  }

  return events.map((event) => ({
    event,
    impact: impactByEvent.get(event.id) ?? null,
    driver: event.driver_id ? driverById.get(event.driver_id) ?? null : null,
    vectors: vectorsByEvent.get(event.id) ?? [],
  }));
}

export interface SignalDetail extends EventWithVectors {
  driverMetadata: DriverMetadata | null;
}

export async function getSignalDetail(eventId: string): Promise<SignalDetail | null> {
  const { data: event, error: eventError } = await supabase
    .from("source_events")
    .select("*")
    .eq("id", eventId)
    .maybeSingle();
  if (eventError) throw eventError;
  if (!event) return null;

  const [{ data: impact }, { data: vectors }, driverResult] = await Promise.all([
    supabase.from("event_driver_impacts").select("*").eq("event_id", eventId).maybeSingle(),
    supabase.from("crop_driver_impact_vectors").select("*").eq("event_id", eventId),
    event.driver_id
      ? supabase.from("drivers").select("*").eq("id", event.driver_id).maybeSingle()
      : Promise.resolve({ data: null as Driver | null }),
  ]);

  const driver = driverResult.data;
  let driverMetadata: DriverMetadata | null = null;
  if (driver) {
    const { data } = await supabase
      .from("driver_metadata")
      .select("*")
      .eq("driver_id", driver.id)
      .maybeSingle();
    driverMetadata = data ?? null;
  }

  return {
    event,
    impact: (impact as EventDriverImpact | null) ?? null,
    driver: driver ?? null,
    vectors: vectors ?? [],
    driverMetadata,
  };
}

export async function getRecentWeeklyBriefs(limit = 10): Promise<WeeklyBrief[]> {
  const { data, error } = await supabase
    .from("weekly_briefs")
    .select("*")
    .order("week_start", { ascending: false })
    .limit(limit);
  if (error) throw error;
  return data ?? [];
}

export interface BriefDetail {
  brief: WeeklyBrief;
  auditTrail: SourceAuditTrail[];
}

export async function getBriefDetail(briefId: string): Promise<BriefDetail | null> {
  const { data: brief, error } = await supabase
    .from("weekly_briefs")
    .select("*")
    .eq("id", briefId)
    .maybeSingle();
  if (error) throw error;
  if (!brief) return null;

  const { data: auditTrail, error: auditError } = await supabase
    .from("source_audit_trail")
    .select("*")
    .eq("brief_id", briefId)
    .order("created_at", { ascending: true });
  if (auditError) throw auditError;

  return { brief, auditTrail: auditTrail ?? [] };
}

/** Crop code lookup — small, static reference table; fetched once per request. */
export async function getCropsByCode(): Promise<Map<string, Crop>> {
  const { data, error } = await supabase.from("crops").select("*");
  if (error) throw error;
  return new Map((data ?? []).map((c) => [c.code, c]));
}
