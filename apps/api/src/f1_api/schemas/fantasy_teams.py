from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Ref = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class PriceOut(BaseModel):
    ref: str
    name: str
    price: int  # tenths of a million


class PricesOut(BaseModel):
    season: int
    round: int | None
    drivers: list[PriceOut]
    constructors: list[PriceOut]


class TeamOut(BaseModel):
    name: str
    driver_refs: list[str]
    constructor_refs: list[str]
    captain_ref: str
    cost: int | None  # at current prices; None when a pick has no current price


class FantasyTeamState(BaseModel):
    season: int
    round: int | None  # the round the team counts for next; None after the season
    locks_at: datetime | None
    locked: bool
    budget: int
    team: TeamOut | None
    prices: PricesOut


class TeamIn(BaseModel):
    season: int = Field(ge=1950, le=2100)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=30)]
    # Counts are checked by f1_core.fantasy.validate_team so clients get specific codes.
    driver_refs: list[Ref] = Field(max_length=10)
    constructor_refs: list[Ref] = Field(max_length=10)
    captain_ref: Ref
