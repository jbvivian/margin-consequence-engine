import type { Database } from "@/types/database";

type Tables = Database["public"]["Tables"];

export type CropMarginSnapshot = Tables["crop_margin_snapshots"]["Row"];
export type RotationMarginSnapshot = Tables["rotation_margin_snapshots"]["Row"];
export type SourceEvent = Tables["source_events"]["Row"];
export type EventDriverImpact = Tables["event_driver_impacts"]["Row"];
export type CropDriverImpactVector = Tables["crop_driver_impact_vectors"]["Row"];
export type ConsequenceMap = Tables["consequence_maps"]["Row"];
export type Driver = Tables["drivers"]["Row"];
export type DriverMetadata = Tables["driver_metadata"]["Row"];
export type Crop = Tables["crops"]["Row"];
export type WeeklyBrief = Tables["weekly_briefs"]["Row"];
export type SourceAuditTrail = Tables["source_audit_trail"]["Row"];

export interface EventWithVectors {
  event: SourceEvent;
  impact: EventDriverImpact | null;
  driver: Driver | null;
  vectors: CropDriverImpactVector[];
}
