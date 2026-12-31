from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from f1_api.schemas.live import SectorColor
from f1_api.schemas.standings import DriverRef

# waiting: tried again within hours; missing: the source hasn't got it; failed: our mistake
TelemetryStatusName = Literal["pending", "processing", "ready", "waiting", "missing", "failed"]


class TelemetrySessionOut(BaseModel):
    season: int
    round: int
    race_name: str
    type: str
    starts_at: datetime
    telemetry_status: TelemetryStatusName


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
    status: Literal["pending", "processing", "waiting"]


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


class TrackCornerOut(BaseModel):
    """Found from the line's curvature. `number` counts from the start line; `turns` holds the
    circuit's own turn numbers, and is empty when they aren't known or this bend has none."""

    number: int
    turns: list[int]
    start_m: float
    apex_m: float
    end_m: float
    direction: Literal["left", "right"]
    turn_deg: float
    radius_m: float


class TurnOut(BaseModel):
    number: int
    at_m: float


class CircuitSettingOut(BaseModel):
    """What kind of place it is, for choosing scenery. The scenery is generic, not a survey."""

    kind: Literal["permanent", "street", "hybrid"]
    surroundings: Literal["parkland", "desert", "urban"]


class TrackLineOut(BaseModel):
    """The line cars drove, rebuilt from many laps' positions. Metres, evenly spaced, starting at
    the timing line and closed: the last station is one step before the first. Not a surveyed
    centre line."""

    length_m: float
    step_m: float
    x: list[float]
    y: list[float]
    z: list[float] | None  # metres above the lowest point; null when the source had no elevation
    corners: list[TrackCornerOut]
    turns: list[TurnOut]  # the circuit's own numbered turns; empty when they aren't known
    setting: CircuitSettingOut | None
    sectors_m: list[float]  # where sectors 1 and 2 end; empty when sector times are missing
    laps_used: int
    spread_m: float  # typical sideways scatter of the laps about the line


class PathOut(BaseModel):
    """Where one lap's car was along the circuit at each telemetry sample."""

    time_s: list[float]
    progress_m: list[float]  # along the circuit line, only ever increasing
    lateral_m: list[float]  # measured offset, positive to the left; a few metres of noise
    complete: bool  # the telemetry covers the whole lap
    start_ok: bool  # false: the feed's lap start time is wrong, so don't trust gaps to other laps
    start_offset_m: float


class CornerLapOut(BaseModel):
    entry_kph: float
    min_kph: float
    min_at_m: float
    exit_kph: float
    gear_at_min: int
    brake_start_m: float | None
    brake_s: float | None
    throttle_on_m: float | None
    full_throttle_m: float | None
    time_s: float
    resolution_m: float  # distance covered between samples: braking points are no finer than this


class CornerCompareOut(BaseModel):
    numbers: list[int]  # our count from the start line; more than one for a chicane
    turns: list[int]  # the circuit's own turn numbers, empty when not known
    apex_m: float
    start_m: float  # the zone from the top speed before the corner to the top speed after it
    end_m: float
    a: CornerLapOut
    b: CornerLapOut
    delta_s: float  # time_b - time_a in this zone; positive means a was quicker here
    reliable: bool
    notes: list[str]


class CornersOut(BaseModel):
    corners: list[CornerCompareOut]
