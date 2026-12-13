from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class LeaderboardEntry(BaseModel):
    rank: int
    team_name: str
    user_display: str  # display name only: never an email or user id
    total: int
    last_round: int | None  # points in the latest scored round
    trend: Literal["up", "down", "same"]


class Leaderboard(BaseModel):
    season: int
    scope: str
    page: int
    page_size: int
    total_entries: int
    entries: list[LeaderboardEntry]
    me: LeaderboardEntry | None
    updated_at: datetime
