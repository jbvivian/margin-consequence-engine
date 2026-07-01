"""Countervailing signal checks (Guardrail §7).

Every negative pressure signal must ship with its offsetting checks — the
things that, if true, would weaken or reverse the read. In v1 the checks are
seeded per driver in driver_metadata.countervailing_checks; this module turns
them into structured, per-signal records for the consequence map and audit
trail.

v1 scope note: with no live ingestion yet (that's Phase 6), the engine cannot
EVALUATE most checks against data — it can only attach them as explicit
open questions. That is deliberate honesty, not a gap: an unevaluated check
is listed as 'unevaluated', never silently dropped, and never guessed at.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict

from backend.schemas import DriverMetadataRead


class CheckState(str, Enum):
    UNEVALUATED = "unevaluated"   # no data source wired up yet (pre-Phase 6)
    SUPPORTS = "supports"         # check evaluated: offsets the signal
    REFUTES = "refutes"           # check evaluated: does not offset


class CountervailingCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str
    state: CheckState = CheckState.UNEVALUATED
    evidence: Optional[str] = None  # populated when a check is actually evaluated


def checks_for_driver(metadata: Optional[DriverMetadataRead]) -> list[CountervailingCheck]:
    """The seeded countervailing checks for a driver, as structured records.

    Returns an empty list only when the driver has no seeded checks at all —
    in that case the consequence map must still record that explicitly (the
    requirement is 'every negative pressure signal includes countervailing
    checks', so an empty list is itself a visible data-quality fact).
    """
    if metadata is None or not metadata.countervailing_checks:
        return []
    return [
        CountervailingCheck(description=str(item))
        for item in metadata.countervailing_checks
    ]
