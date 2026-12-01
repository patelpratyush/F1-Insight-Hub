from pydantic import BaseModel

from f1_api.schemas.standings import DriverRef


class StintOut(BaseModel):
    n: int
    compound: str  # SOFT MEDIUM HARD INTERMEDIATE WET, or UNKNOWN when the source had none
    lap_start: int
    lap_end: int  # an open stint (still running at the flag) ends at total_laps
    laps: int


class PitStopOut(BaseModel):
    lap: int
    duration_ms: int | None


class DriverStrategy(BaseModel):
    driver: DriverRef
    stints: list[StintOut]
    pit_stops: list[PitStopOut]


class RaceStrategy(BaseModel):
    drivers: list[DriverStrategy]
    total_laps: int  # 0 when the race has no lap, stint or pit data yet
