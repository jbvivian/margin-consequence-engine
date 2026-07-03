export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  // Allows to automatically instantiate createClient with right options
  // instead of createClient<Database, { PostgrestVersion: 'XX' }>(URL, KEY)
  __InternalSupabase: {
    PostgrestVersion: "14.5"
  }
  public: {
    Tables: {
      consequence_maps: {
        Row: {
          alternative_explanations: Json | null
          assumptions: Json | null
          confidence: string
          consequence_type: string
          crop_id: string | null
          direction: string | null
          event_id: string
          evidence: Json | null
          generated_at: string
          id: string
          recommended_action: string | null
          severity: string | null
          structured_output: Json
          time_horizon: string | null
        }
        Insert: {
          alternative_explanations?: Json | null
          assumptions?: Json | null
          confidence: string
          consequence_type: string
          crop_id?: string | null
          direction?: string | null
          event_id: string
          evidence?: Json | null
          generated_at?: string
          id?: string
          recommended_action?: string | null
          severity?: string | null
          structured_output: Json
          time_horizon?: string | null
        }
        Update: {
          alternative_explanations?: Json | null
          assumptions?: Json | null
          confidence?: string
          consequence_type?: string
          crop_id?: string | null
          direction?: string | null
          event_id?: string
          evidence?: Json | null
          generated_at?: string
          id?: string
          recommended_action?: string | null
          severity?: string | null
          structured_output?: Json
          time_horizon?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "consequence_maps_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "consequence_maps_event_id_fkey"
            columns: ["event_id"]
            isOneToOne: false
            referencedRelation: "source_events"
            referencedColumns: ["id"]
          },
        ]
      }
      conversion_multipliers: {
        Row: {
          application_rate: number | null
          application_rate_unit: string | null
          confidence: string
          created_at: string
          crop_id: string
          crop_year_id: string
          driver_id: string
          formula: string | null
          id: string
          ledger_line_category: string
          method: string | null
          multiplier: number | null
          region_id: string
          source: string
          unit_from: string
          unit_to: string
        }
        Insert: {
          application_rate?: number | null
          application_rate_unit?: string | null
          confidence: string
          created_at?: string
          crop_id: string
          crop_year_id: string
          driver_id: string
          formula?: string | null
          id?: string
          ledger_line_category: string
          method?: string | null
          multiplier?: number | null
          region_id: string
          source: string
          unit_from: string
          unit_to: string
        }
        Update: {
          application_rate?: number | null
          application_rate_unit?: string | null
          confidence?: string
          created_at?: string
          crop_id?: string
          crop_year_id?: string
          driver_id?: string
          formula?: string | null
          id?: string
          ledger_line_category?: string
          method?: string | null
          multiplier?: number | null
          region_id?: string
          source?: string
          unit_from?: string
          unit_to?: string
        }
        Relationships: [
          {
            foreignKeyName: "conversion_multipliers_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "conversion_multipliers_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "conversion_multipliers_driver_id_fkey"
            columns: ["driver_id"]
            isOneToOne: false
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "conversion_multipliers_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
        ]
      }
      crop_critical_stages: {
        Row: {
          confidence: string
          created_at: string
          crop_id: string
          crop_year_id: string
          id: string
          month: number
          region_id: string
          source: string
          stage_name: string
        }
        Insert: {
          confidence: string
          created_at?: string
          crop_id: string
          crop_year_id: string
          id?: string
          month: number
          region_id: string
          source: string
          stage_name: string
        }
        Update: {
          confidence?: string
          created_at?: string
          crop_id?: string
          crop_year_id?: string
          id?: string
          month?: number
          region_id?: string
          source?: string
          stage_name?: string
        }
        Relationships: [
          {
            foreignKeyName: "crop_critical_stages_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_critical_stages_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_critical_stages_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
        ]
      }
      crop_driver_impact_vectors: {
        Row: {
          confidence: string
          conversion_multiplier_id: string | null
          created_at: string
          crop_id: string
          direction: string
          driver_id: string
          event_driver_impact_id: string
          event_id: string
          id: string
          is_directional_only: boolean
          normalized_impact: number | null
          normalized_unit: string | null
        }
        Insert: {
          confidence: string
          conversion_multiplier_id?: string | null
          created_at?: string
          crop_id: string
          direction: string
          driver_id: string
          event_driver_impact_id: string
          event_id: string
          id?: string
          is_directional_only?: boolean
          normalized_impact?: number | null
          normalized_unit?: string | null
        }
        Update: {
          confidence?: string
          conversion_multiplier_id?: string | null
          created_at?: string
          crop_id?: string
          direction?: string
          driver_id?: string
          event_driver_impact_id?: string
          event_id?: string
          id?: string
          is_directional_only?: boolean
          normalized_impact?: number | null
          normalized_unit?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "crop_driver_impact_vectors_conversion_multiplier_id_fkey"
            columns: ["conversion_multiplier_id"]
            isOneToOne: false
            referencedRelation: "conversion_multipliers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_driver_impact_vectors_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_driver_impact_vectors_driver_id_fkey"
            columns: ["driver_id"]
            isOneToOne: false
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_driver_impact_vectors_event_driver_impact_id_fkey"
            columns: ["event_driver_impact_id"]
            isOneToOne: false
            referencedRelation: "event_driver_impacts"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_driver_impact_vectors_event_id_fkey"
            columns: ["event_id"]
            isOneToOne: false
            referencedRelation: "source_events"
            referencedColumns: ["id"]
          },
        ]
      }
      crop_margin_snapshots: {
        Row: {
          calculated_at: string
          confidence: string
          crop_id: string
          crop_year_id: string
          expected_return_per_acre: number | null
          expected_revenue_per_acre: number | null
          expected_yield: number | null
          id: string
          margin_buffer: number | null
          operating_capital_base: number | null
          operating_cost_per_acre: number | null
          pivot_distance: number | null
          region_id: string
          return_on_operating_capital: number | null
          rotation_id: string | null
          smoothed_price: number | null
          snapshot_date: string
          total_cost_per_acre: number | null
          urgency_status: string | null
        }
        Insert: {
          calculated_at?: string
          confidence?: string
          crop_id: string
          crop_year_id: string
          expected_return_per_acre?: number | null
          expected_revenue_per_acre?: number | null
          expected_yield?: number | null
          id?: string
          margin_buffer?: number | null
          operating_capital_base?: number | null
          operating_cost_per_acre?: number | null
          pivot_distance?: number | null
          region_id: string
          return_on_operating_capital?: number | null
          rotation_id?: string | null
          smoothed_price?: number | null
          snapshot_date: string
          total_cost_per_acre?: number | null
          urgency_status?: string | null
        }
        Update: {
          calculated_at?: string
          confidence?: string
          crop_id?: string
          crop_year_id?: string
          expected_return_per_acre?: number | null
          expected_revenue_per_acre?: number | null
          expected_yield?: number | null
          id?: string
          margin_buffer?: number | null
          operating_capital_base?: number | null
          operating_cost_per_acre?: number | null
          pivot_distance?: number | null
          region_id?: string
          return_on_operating_capital?: number | null
          rotation_id?: string | null
          smoothed_price?: number | null
          snapshot_date?: string
          total_cost_per_acre?: number | null
          urgency_status?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "crop_margin_snapshots_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_margin_snapshots_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_margin_snapshots_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "crop_margin_snapshots_rotation_id_fkey"
            columns: ["rotation_id"]
            isOneToOne: false
            referencedRelation: "rotation_systems"
            referencedColumns: ["id"]
          },
        ]
      }
      crop_years: {
        Row: {
          created_at: string
          end_date: string | null
          id: string
          start_date: string | null
          year: number
        }
        Insert: {
          created_at?: string
          end_date?: string | null
          id?: string
          start_date?: string | null
          year: number
        }
        Update: {
          created_at?: string
          end_date?: string | null
          id?: string
          start_date?: string | null
          year?: number
        }
        Relationships: []
      }
      crops: {
        Row: {
          code: string
          created_at: string
          id: string
          name: string
        }
        Insert: {
          code: string
          created_at?: string
          id?: string
          name: string
        }
        Update: {
          code?: string
          created_at?: string
          id?: string
          name?: string
        }
        Relationships: []
      }
      driver_metadata: {
        Row: {
          affected_ledger_lines: string[] | null
          confirmation_metrics: Json | null
          countervailing_checks: Json | null
          created_at: string
          decision_window: string | null
          default_materiality: string | null
          default_urgency: string | null
          driver_id: string
          elasticity_after_lockin: string | null
          elasticity_before_lockin: string | null
          id: string
          impact_realization_lag_days: number | null
          is_production_risk: boolean
          materiality_threshold: number | null
          materiality_threshold_unit: string | null
          normalization_method: string | null
          signal_frequency: string | null
          source_confidence_required: string | null
          timing_relevance: string | null
        }
        Insert: {
          affected_ledger_lines?: string[] | null
          confirmation_metrics?: Json | null
          countervailing_checks?: Json | null
          created_at?: string
          decision_window?: string | null
          default_materiality?: string | null
          default_urgency?: string | null
          driver_id: string
          elasticity_after_lockin?: string | null
          elasticity_before_lockin?: string | null
          id?: string
          impact_realization_lag_days?: number | null
          is_production_risk?: boolean
          materiality_threshold?: number | null
          materiality_threshold_unit?: string | null
          normalization_method?: string | null
          signal_frequency?: string | null
          source_confidence_required?: string | null
          timing_relevance?: string | null
        }
        Update: {
          affected_ledger_lines?: string[] | null
          confirmation_metrics?: Json | null
          countervailing_checks?: Json | null
          created_at?: string
          decision_window?: string | null
          default_materiality?: string | null
          default_urgency?: string | null
          driver_id?: string
          elasticity_after_lockin?: string | null
          elasticity_before_lockin?: string | null
          id?: string
          impact_realization_lag_days?: number | null
          is_production_risk?: boolean
          materiality_threshold?: number | null
          materiality_threshold_unit?: string | null
          normalization_method?: string | null
          signal_frequency?: string | null
          source_confidence_required?: string | null
          timing_relevance?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "driver_metadata_driver_id_fkey"
            columns: ["driver_id"]
            isOneToOne: true
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
        ]
      }
      drivers: {
        Row: {
          affects_corn: boolean
          affects_soy: boolean
          category: string
          created_at: string
          description: string | null
          id: string
          name: string
        }
        Insert: {
          affects_corn?: boolean
          affects_soy?: boolean
          category: string
          created_at?: string
          description?: string | null
          id?: string
          name: string
        }
        Update: {
          affects_corn?: boolean
          affects_soy?: boolean
          category?: string
          created_at?: string
          description?: string | null
          id?: string
          name?: string
        }
        Relationships: []
      }
      enterprise_ledger_lines: {
        Row: {
          amount_per_acre: number
          category: string
          conversion_multiplier_id: string | null
          cost_class: string | null
          created_at: string
          driver_id: string | null
          id: string
          include_in_metrics: boolean
          ledger_id: string
          line_type: string
          notes: string | null
          price: number | null
          quantity: number | null
          unit: string | null
        }
        Insert: {
          amount_per_acre: number
          category: string
          conversion_multiplier_id?: string | null
          cost_class?: string | null
          created_at?: string
          driver_id?: string | null
          id?: string
          include_in_metrics?: boolean
          ledger_id: string
          line_type: string
          notes?: string | null
          price?: number | null
          quantity?: number | null
          unit?: string | null
        }
        Update: {
          amount_per_acre?: number
          category?: string
          conversion_multiplier_id?: string | null
          cost_class?: string | null
          created_at?: string
          driver_id?: string | null
          id?: string
          include_in_metrics?: boolean
          ledger_id?: string
          line_type?: string
          notes?: string | null
          price?: number | null
          quantity?: number | null
          unit?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "enterprise_ledger_lines_ledger_id_fkey"
            columns: ["ledger_id"]
            isOneToOne: false
            referencedRelation: "enterprise_ledgers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "fk_ledger_lines_conversion"
            columns: ["conversion_multiplier_id"]
            isOneToOne: false
            referencedRelation: "conversion_multipliers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "fk_ledger_lines_driver"
            columns: ["driver_id"]
            isOneToOne: false
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
        ]
      }
      enterprise_ledgers: {
        Row: {
          confidence: string
          created_at: string
          crop_id: string
          crop_year_id: string
          id: string
          name: string | null
          region_id: string
          source: string | null
        }
        Insert: {
          confidence?: string
          created_at?: string
          crop_id: string
          crop_year_id: string
          id?: string
          name?: string | null
          region_id: string
          source?: string | null
        }
        Update: {
          confidence?: string
          created_at?: string
          crop_id?: string
          crop_year_id?: string
          id?: string
          name?: string | null
          region_id?: string
          source?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "enterprise_ledgers_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "enterprise_ledgers_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "enterprise_ledgers_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
        ]
      }
      event_driver_impacts: {
        Row: {
          confidence: string
          created_at: string
          direction: string
          driver_id: string
          event_id: string
          id: string
          is_directional_only: boolean
          magnitude: number | null
          magnitude_unit: string | null
        }
        Insert: {
          confidence: string
          created_at?: string
          direction: string
          driver_id: string
          event_id: string
          id?: string
          is_directional_only?: boolean
          magnitude?: number | null
          magnitude_unit?: string | null
        }
        Update: {
          confidence?: string
          created_at?: string
          direction?: string
          driver_id?: string
          event_id?: string
          id?: string
          is_directional_only?: boolean
          magnitude?: number | null
          magnitude_unit?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "event_driver_impacts_driver_id_fkey"
            columns: ["driver_id"]
            isOneToOne: false
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "event_driver_impacts_event_id_fkey"
            columns: ["event_id"]
            isOneToOne: false
            referencedRelation: "source_events"
            referencedColumns: ["id"]
          },
        ]
      }
      ledger_assumptions: {
        Row: {
          assumption_type: string
          confidence: string
          created_at: string
          id: string
          ledger_id: string
          source: string
          unit: string
          value: number
        }
        Insert: {
          assumption_type: string
          confidence?: string
          created_at?: string
          id?: string
          ledger_id: string
          source: string
          unit: string
          value: number
        }
        Update: {
          assumption_type?: string
          confidence?: string
          created_at?: string
          id?: string
          ledger_id?: string
          source?: string
          unit?: string
          value?: number
        }
        Relationships: [
          {
            foreignKeyName: "ledger_assumptions_ledger_id_fkey"
            columns: ["ledger_id"]
            isOneToOne: false
            referencedRelation: "enterprise_ledgers"
            referencedColumns: ["id"]
          },
        ]
      }
      narrative_explanations: {
        Row: {
          confidence_caveats: string
          consequence_map_id: string
          explanation: string
          generated_at: string
          id: string
          input_hash: string
          model_id: string
          prompt_version: string
          what_could_offset_it: string
          what_to_watch_next: string
          why_it_matters: string
        }
        Insert: {
          confidence_caveats: string
          consequence_map_id: string
          explanation: string
          generated_at?: string
          id?: string
          input_hash: string
          model_id: string
          prompt_version: string
          what_could_offset_it: string
          what_to_watch_next: string
          why_it_matters: string
        }
        Update: {
          confidence_caveats?: string
          consequence_map_id?: string
          explanation?: string
          generated_at?: string
          id?: string
          input_hash?: string
          model_id?: string
          prompt_version?: string
          what_could_offset_it?: string
          what_to_watch_next?: string
          why_it_matters?: string
        }
        Relationships: [
          {
            foreignKeyName: "narrative_explanations_consequence_map_id_fkey"
            columns: ["consequence_map_id"]
            isOneToOne: true
            referencedRelation: "consequence_maps"
            referencedColumns: ["id"]
          },
        ]
      }
      price_derived_metrics: {
        Row: {
          calculated_at: string
          confidence: string
          id: string
          inputs: Json | null
          method: string | null
          metric_date: string
          metric_type: string
          series_id: string
          value: number
        }
        Insert: {
          calculated_at?: string
          confidence?: string
          id?: string
          inputs?: Json | null
          method?: string | null
          metric_date: string
          metric_type: string
          series_id: string
          value: number
        }
        Update: {
          calculated_at?: string
          confidence?: string
          id?: string
          inputs?: Json | null
          method?: string | null
          metric_date?: string
          metric_type?: string
          series_id?: string
          value?: number
        }
        Relationships: [
          {
            foreignKeyName: "price_derived_metrics_series_id_fkey"
            columns: ["series_id"]
            isOneToOne: false
            referencedRelation: "price_series"
            referencedColumns: ["id"]
          },
        ]
      }
      price_observations: {
        Row: {
          confidence: string
          created_at: string
          id: string
          is_seed: boolean
          obs_date: string
          series_id: string
          source_url: string | null
          unit: string
          value: number
        }
        Insert: {
          confidence?: string
          created_at?: string
          id?: string
          is_seed?: boolean
          obs_date: string
          series_id: string
          source_url?: string | null
          unit: string
          value: number
        }
        Update: {
          confidence?: string
          created_at?: string
          id?: string
          is_seed?: boolean
          obs_date?: string
          series_id?: string
          source_url?: string | null
          unit?: string
          value?: number
        }
        Relationships: [
          {
            foreignKeyName: "price_observations_series_id_fkey"
            columns: ["series_id"]
            isOneToOne: false
            referencedRelation: "price_series"
            referencedColumns: ["id"]
          },
        ]
      }
      price_series: {
        Row: {
          created_at: string
          crop_id: string | null
          description: string | null
          frequency: string | null
          id: string
          name: string
          region_id: string | null
          series_type: string
          source: string
          unit: string
        }
        Insert: {
          created_at?: string
          crop_id?: string | null
          description?: string | null
          frequency?: string | null
          id?: string
          name: string
          region_id?: string | null
          series_type: string
          source: string
          unit: string
        }
        Update: {
          created_at?: string
          crop_id?: string | null
          description?: string | null
          frequency?: string | null
          id?: string
          name?: string
          region_id?: string | null
          series_type?: string
          source?: string
          unit?: string
        }
        Relationships: [
          {
            foreignKeyName: "price_series_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "price_series_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
        ]
      }
      regions: {
        Row: {
          created_at: string
          description: string | null
          id: string
          name: string
          productivity_tier: string
          state: string
        }
        Insert: {
          created_at?: string
          description?: string | null
          id?: string
          name: string
          productivity_tier: string
          state: string
        }
        Update: {
          created_at?: string
          description?: string | null
          id?: string
          name?: string
          productivity_tier?: string
          state?: string
        }
        Relationships: []
      }
      rotation_crop_members: {
        Row: {
          created_at: string
          crop_id: string
          id: string
          rotation_id: string
          weight: number
        }
        Insert: {
          created_at?: string
          crop_id: string
          id?: string
          rotation_id: string
          weight: number
        }
        Update: {
          created_at?: string
          crop_id?: string
          id?: string
          rotation_id?: string
          weight?: number
        }
        Relationships: [
          {
            foreignKeyName: "rotation_crop_members_crop_id_fkey"
            columns: ["crop_id"]
            isOneToOne: false
            referencedRelation: "crops"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rotation_crop_members_rotation_id_fkey"
            columns: ["rotation_id"]
            isOneToOne: false
            referencedRelation: "rotation_systems"
            referencedColumns: ["id"]
          },
        ]
      }
      rotation_margin_snapshots: {
        Row: {
          calculated_at: string
          corn_return_per_acre: number | null
          corn_roi: number | null
          crop_year_id: string
          id: string
          margin_buffer_spread: number | null
          ratio_divergence_flag: boolean | null
          raw_return_spread: number | null
          risk_adjusted_rotation_posture: string | null
          roi_spread: number | null
          rotation_id: string
          rotation_materiality_delta: number | null
          rotation_posture: string | null
          snapshot_date: string
          soy_corn_price_ratio: number | null
          soy_return_per_acre: number | null
          soy_roi: number | null
          summary_status: string | null
        }
        Insert: {
          calculated_at?: string
          corn_return_per_acre?: number | null
          corn_roi?: number | null
          crop_year_id: string
          id?: string
          margin_buffer_spread?: number | null
          ratio_divergence_flag?: boolean | null
          raw_return_spread?: number | null
          risk_adjusted_rotation_posture?: string | null
          roi_spread?: number | null
          rotation_id: string
          rotation_materiality_delta?: number | null
          rotation_posture?: string | null
          snapshot_date: string
          soy_corn_price_ratio?: number | null
          soy_return_per_acre?: number | null
          soy_roi?: number | null
          summary_status?: string | null
        }
        Update: {
          calculated_at?: string
          corn_return_per_acre?: number | null
          corn_roi?: number | null
          crop_year_id?: string
          id?: string
          margin_buffer_spread?: number | null
          ratio_divergence_flag?: boolean | null
          raw_return_spread?: number | null
          risk_adjusted_rotation_posture?: string | null
          roi_spread?: number | null
          rotation_id?: string
          rotation_materiality_delta?: number | null
          rotation_posture?: string | null
          snapshot_date?: string
          soy_corn_price_ratio?: number | null
          soy_return_per_acre?: number | null
          soy_roi?: number | null
          summary_status?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "rotation_margin_snapshots_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rotation_margin_snapshots_rotation_id_fkey"
            columns: ["rotation_id"]
            isOneToOne: false
            referencedRelation: "rotation_systems"
            referencedColumns: ["id"]
          },
        ]
      }
      rotation_systems: {
        Row: {
          created_at: string
          description: string | null
          id: string
          name: string
          region_id: string
        }
        Insert: {
          created_at?: string
          description?: string | null
          id?: string
          name: string
          region_id: string
        }
        Update: {
          created_at?: string
          description?: string | null
          id?: string
          name?: string
          region_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "rotation_systems_region_id_fkey"
            columns: ["region_id"]
            isOneToOne: false
            referencedRelation: "regions"
            referencedColumns: ["id"]
          },
        ]
      }
      rotation_thresholds: {
        Row: {
          confidence: string
          created_at: string
          crop_year_id: string | null
          id: string
          rotation_id: string
          source: string
          threshold_type: string
          value: number
        }
        Insert: {
          confidence: string
          created_at?: string
          crop_year_id?: string | null
          id?: string
          rotation_id: string
          source: string
          threshold_type: string
          value: number
        }
        Update: {
          confidence?: string
          created_at?: string
          crop_year_id?: string | null
          id?: string
          rotation_id?: string
          source?: string
          threshold_type?: string
          value?: number
        }
        Relationships: [
          {
            foreignKeyName: "rotation_thresholds_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rotation_thresholds_rotation_id_fkey"
            columns: ["rotation_id"]
            isOneToOne: false
            referencedRelation: "rotation_systems"
            referencedColumns: ["id"]
          },
        ]
      }
      source_audit_trail: {
        Row: {
          brief_id: string | null
          confidence: string | null
          created_at: string
          event_id: string | null
          id: string
          snapshot_id: string | null
          source_type: string
          source_url: string | null
          used_for: string | null
        }
        Insert: {
          brief_id?: string | null
          confidence?: string | null
          created_at?: string
          event_id?: string | null
          id?: string
          snapshot_id?: string | null
          source_type: string
          source_url?: string | null
          used_for?: string | null
        }
        Update: {
          brief_id?: string | null
          confidence?: string | null
          created_at?: string
          event_id?: string | null
          id?: string
          snapshot_id?: string | null
          source_type?: string
          source_url?: string | null
          used_for?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "source_audit_trail_brief_id_fkey"
            columns: ["brief_id"]
            isOneToOne: false
            referencedRelation: "weekly_briefs"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "source_audit_trail_event_id_fkey"
            columns: ["event_id"]
            isOneToOne: false
            referencedRelation: "source_events"
            referencedColumns: ["id"]
          },
        ]
      }
      source_events: {
        Row: {
          confidence: string
          created_at: string
          description: string | null
          driver_id: string | null
          event_date: string
          event_type: string
          headline: string
          id: string
          is_seed: boolean
          source_url: string | null
        }
        Insert: {
          confidence?: string
          created_at?: string
          description?: string | null
          driver_id?: string | null
          event_date: string
          event_type: string
          headline: string
          id?: string
          is_seed?: boolean
          source_url?: string | null
        }
        Update: {
          confidence?: string
          created_at?: string
          description?: string | null
          driver_id?: string | null
          event_date?: string
          event_type?: string
          headline?: string
          id?: string
          is_seed?: boolean
          source_url?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "source_events_driver_id_fkey"
            columns: ["driver_id"]
            isOneToOne: false
            referencedRelation: "drivers"
            referencedColumns: ["id"]
          },
        ]
      }
      weekly_briefs: {
        Row: {
          confidence: string
          corn_section: string | null
          countervailing_section: string | null
          crop_year_id: string | null
          executive_summary: string | null
          generated_at: string
          id: string
          input_hash: string | null
          model_id: string | null
          prompt_version: string | null
          rotation_id: string | null
          rotation_section: string | null
          soy_section: string | null
          top_signals: Json | null
          watch_next_section: string | null
          week_start: string
        }
        Insert: {
          confidence?: string
          corn_section?: string | null
          countervailing_section?: string | null
          crop_year_id?: string | null
          executive_summary?: string | null
          generated_at?: string
          id?: string
          input_hash?: string | null
          model_id?: string | null
          prompt_version?: string | null
          rotation_id?: string | null
          rotation_section?: string | null
          soy_section?: string | null
          top_signals?: Json | null
          watch_next_section?: string | null
          week_start: string
        }
        Update: {
          confidence?: string
          corn_section?: string | null
          countervailing_section?: string | null
          crop_year_id?: string | null
          executive_summary?: string | null
          generated_at?: string
          id?: string
          input_hash?: string | null
          model_id?: string | null
          prompt_version?: string | null
          rotation_id?: string | null
          rotation_section?: string | null
          soy_section?: string | null
          top_signals?: Json | null
          watch_next_section?: string | null
          week_start?: string
        }
        Relationships: [
          {
            foreignKeyName: "weekly_briefs_crop_year_id_fkey"
            columns: ["crop_year_id"]
            isOneToOne: false
            referencedRelation: "crop_years"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "weekly_briefs_rotation_id_fkey"
            columns: ["rotation_id"]
            isOneToOne: false
            referencedRelation: "rotation_systems"
            referencedColumns: ["id"]
          },
        ]
      }
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      [_ in never]: never
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  public: {
    Enums: {},
  },
} as const
