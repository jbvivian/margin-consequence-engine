"""Closed vocabularies mirrored from CHECK constraints, column comments, and
ARCHITECTURE_GUARDRAILS.md / DATA_DICTIONARY.md. Values are verified against
what is actually stored in the seeded database (see Phase 2 session notes).

Where the database leaves a text column unconstrained on purpose (categories
expected to grow with real data — e.g. source_events.event_type,
ledger_assumptions.assumption_type), the corresponding schema field stays
`str`, not an enum. Enums are reserved for genuinely closed sets.
"""

from enum import Enum


class ConfidenceLevel(str, Enum):
    """The nine canonical labels — ARCHITECTURE_GUARDRAILS.md §9."""

    HIGH = "High confidence"
    MEDIUM = "Medium confidence"
    LOW = "Low confidence"
    PROXY = "Proxy data"
    MANUAL = "Manual input"
    SEEDED = "Seeded demo data"
    CONFIRMED = "Confirmed observation"
    DIRECTIONAL_ONLY = "Directional only"
    NORMALIZED_ESTIMATE = "Normalized estimate"


class Unit(str, Enum):
    """DATA_DICTIONARY.md "Units" table."""

    USD_PER_BUSHEL = "USD_PER_BUSHEL"
    USD_PER_TON = "USD_PER_TON"
    USD_PER_GALLON = "USD_PER_GALLON"
    USD_PER_ACRE = "USD_PER_ACRE"
    LB_PER_ACRE = "LB_PER_ACRE"
    GALLON_PER_ACRE = "GALLON_PER_ACRE"
    BUSHELS_PER_ACRE = "BUSHELS_PER_ACRE"
    PERCENT = "PERCENT"


class LineType(str, Enum):
    REVENUE = "revenue"
    COST = "cost"


class CostClass(str, Enum):
    """enterprise_ledger_lines CHECK constraint."""

    OPERATING = "operating"
    OWNERSHIP = "ownership"
    OVERHEAD = "overhead"
    LAND = "land"


class LedgerLineCategory(str, Enum):
    """The granular category set actually seeded from the farmdoc budget
    (DATA_DICTIONARY.md "Enterprise ledger line items (MVP)"). Not DB-enforced
    (the column is text), but kept closed here so a new category is a
    deliberate decision, not a typo that silently lands in the ledger.
    """

    CORN_REVENUE = "corn_revenue"
    SOYBEAN_REVENUE = "soybean_revenue"
    GOVERNMENT_PAYMENTS = "government_payments"
    NITROGEN = "nitrogen"
    PHOSPHORUS = "phosphorus"
    POTASH = "potash"
    CHEMICALS = "chemicals"
    SEED = "seed"
    DRYING = "drying"
    STORAGE = "storage"
    CROP_INSURANCE = "crop_insurance"
    MACHINERY_REPAIRS = "machinery_repairs"
    DIESEL_FUEL = "diesel_fuel"
    HIRED_LABOR = "hired_labor"
    INTEREST_OPERATING = "interest_operating"
    MACHINE_HIRE_LEASE = "machine_hire_lease"
    UTILITIES = "utilities"
    LIGHT_VEHICLE = "light_vehicle"
    BUILDING_REPAIR_RENT = "building_repair_rent"
    FARM_INSURANCE = "farm_insurance"
    MISC_OVERHEAD = "misc_overhead"
    MACHINERY_DEPRECIATION = "machinery_depreciation"
    BUILDING_DEPRECIATION = "building_depreciation"
    LAND_RENT = "land_rent"


class Direction(str, Enum):
    """event_driver_impacts / crop_driver_impact_vectors CHECK constraint."""

    UP = "up"
    DOWN = "down"
    NEUTRAL = "neutral"


class RotationPosture(str, Enum):
    """rotation_margin_snapshots.rotation_posture — table comment."""

    CORN_FAVORED = "corn_favored"
    SOY_FAVORED = "soy_favored"
    NEUTRAL = "neutral"
    MIXED = "mixed"


class UrgencyStatus(str, Enum):
    """crop_margin_snapshots.urgency_status. Not yet locked by a CHECK
    constraint — the deterministic engine (Phase 3) is the actual source of
    truth for this vocabulary. Kept closed here to catch drift early; revisit
    if Phase 3 needs a different set.
    """

    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    NONE = "None"


class DriverCategory(str, Enum):
    """Distinct values live in the seeded drivers table."""

    INPUT_COST = "input_cost"
    CAPITAL_COST = "capital_cost"
    OUTPUT_PRICE = "output_price"
    PRODUCTION_RISK = "production_risk"
    POLICY = "policy"


class ConversionMethod(str, Enum):
    LINEAR = "linear"
    FORMULA = "formula"


class SeriesType(str, Enum):
    """price_series.series_type — table comment."""

    CASH_BID = "cash_bid"
    FUTURES = "futures"
    DIESEL = "diesel"
    FERTILIZER = "fertilizer"
    INTEREST_RATE = "interest_rate"
    WEATHER = "weather"
    RIVER = "river"
    BASIS = "basis"


class MetricType(str, Enum):
    """price_derived_metrics.metric_type — the Guardrail 2.5 smoothing
    waterfall: VWAP -> 14d EMA -> 7d avg -> raw (flagged).
    """

    VWAP = "vwap"
    EMA_14D = "ema_14d"
    AVG_7D = "avg_7d"
    SPOT_SHOCK = "spot_shock"
    BASIS = "basis"
    RAW_FLAGGED = "raw_flagged"


class ConsequenceType(str, Enum):
    """DATA_DICTIONARY.md "Consequence types" — closed, documented list."""

    MARGIN_PRESSURE = "margin_pressure"
    REVENUE_RISK = "revenue_risk"
    YIELD_RISK = "yield_risk"
    INPUT_COST_PRESSURE = "input_cost_pressure"
    WORKING_CAPITAL_PRESSURE = "working_capital_pressure"
    ROTATION_ACREAGE_INCENTIVE = "rotation_acreage_incentive"
    CAPITAL_EFFICIENCY_ROI_SHIFT = "capital_efficiency_roi_shift"
    LOGISTICS_DISRUPTION = "logistics_disruption"
    BASIS_MOVEMENT = "basis_movement"
    DEMAND_SHIFT = "demand_shift"
    SUPPLY_CONSTRAINT = "supply_constraint"
    POLICY_EXPOSURE = "policy_exposure"
    TIMING_RISK = "timing_risk"
    CONTRACTING_RISK = "contracting_risk"
    INSURANCE_RELEVANCE = "insurance_relevance"
    OPERATIONAL_DECISION_POINT = "operational_decision_point"
    MONITORING_REQUIREMENT = "monitoring_requirement"


class SourceAuditType(str, Enum):
    """source_audit_trail.source_type — table comment."""

    OBSERVATION = "observation"
    CONVERSION = "conversion"
    DRIVER = "driver"
    EVENT = "event"
    ASSUMPTION = "assumption"
    LLM_EXPLANATION = "llm_explanation"
