"""Keep the v1 parameter schema stable for existing machine fingerprints."""

from pydantic import Field

from core_contracts.extensions.wake.settings import PlanningSettings


class WakeSettings(PlanningSettings):
    vacation_pattern: str = Field(default="*Urlaub*", min_length=1, max_length=256)
