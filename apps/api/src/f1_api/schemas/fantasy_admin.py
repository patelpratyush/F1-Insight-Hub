import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Points = Annotated[list[Annotated[int, Field(ge=0, le=100)]], Field(min_length=1, max_length=30)]
Bonus = Annotated[int, Field(ge=-100, le=100)]


class RulesIn(BaseModel):
    """Mirrors f1_core.fantasy.rules.ScoringRules (minus the version the server assigns)."""

    model_config = ConfigDict(extra="forbid")
    race_points: Points
    qualifying_points: Points
    position_gained: Bonus
    position_lost: Bonus
    fastest_lap: Bonus
    dnf: Bonus
    dns: Bonus
    sprint_points: Points
    constructor_both_points_bonus: Bonus
    captain_multiplier: Annotated[int, Field(ge=1, le=5)]


class RulesVersionOut(BaseModel):
    version: int
    active: bool


class RescoreIn(BaseModel):
    race_id: uuid.UUID
    rules_version: int = Field(ge=1)


class RescoreOut(BaseModel):
    queued: bool
