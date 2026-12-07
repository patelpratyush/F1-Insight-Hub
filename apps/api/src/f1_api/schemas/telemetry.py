from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from f1_api.schemas.live import SectorColor
from f1_api.schemas.standings import DriverRef


class TelemetrySessionOut(BaseModel):
    season: int
    round: int
    race_name: str
    type: str
    starts_at: datetime
    telemetry_status: str  # pending | processing | ready | failed


class LapOut(BaseModel):
    driver: DriverRef
    lap_number: int
    lap_time_ms: int | None
    sectors_ms: list[int | None]
    sector_colors: list[SectorColor]
    valid: bool  # has processed telemetry, so it can be compared
    compound: str | None
    pit_in: bool
    pit_out: bool


class LapsOut(BaseModel):
    status: Literal["ready"]
    laps: list[LapOut]


class ProcessingOut(BaseModel):
    status: Literal["pending", "processing"]


class ChannelsOut(BaseModel):
    time_s: list[float]
    speed_kph: list[float]
    throttle_pct: list[float]
    brake: list[bool]
    gear: list[int]
    rpm: list[float]


class CompareOut(BaseModel):
    distance_m: list[float]
    a: ChannelsOut
    b: ChannelsOut
    delta_s: list[float]  # time_b - time_a; positive means a is ahead
    truncated: bool
    quality: Literal["good", "degraded"]


class TrackOut(BaseModel):
    x: list[float]
    y: list[float]
