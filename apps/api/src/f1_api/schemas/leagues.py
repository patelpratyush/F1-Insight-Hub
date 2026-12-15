import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class LeagueIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=40)]
    season: int = Field(ge=1950, le=2100)


class JoinIn(BaseModel):
    invite_code: Annotated[str, StringConstraints(max_length=64)]


class LeagueOut(BaseModel):
    id: uuid.UUID
    name: str
    season: int
    invite_code: str | None  # owner only: a removed member never learns a rotated code
    is_owner: bool
    member_count: int
    max_members: int
    created_at: datetime


class LeagueMemberOut(BaseModel):
    user_id: str | None  # null for a deleted account's anonymised membership
    team_name: str | None  # members are shown by fantasy team name, never by email
    is_owner: bool
    joined_at: datetime


class LeagueDetail(LeagueOut):
    members: list[LeagueMemberOut]
