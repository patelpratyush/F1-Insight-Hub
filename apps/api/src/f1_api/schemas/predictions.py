import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from f1_api.schemas.standings import DriverRef

GridSource = Literal["official", "predicted"]


class DriverPredictionOut(BaseModel):
    driver: DriverRef
    team_ref: str
    grid: int = Field(description="Grid slot used by the simulation (1 = pole)")
    win_prob: float
    podium_prob: float
    points_prob: float
    expected_position: float
    position_ci95: tuple[int, int] = Field(description="95% interval of finishing position")
    dnf_prob: float


class PredictionRunOut(BaseModel):
    id: uuid.UUID
    season: int
    round: int
    model_version: str
    created_at: datetime
    grid_source: GridSource = Field(
        description="official = qualifying result; predicted = grid estimated from ratings"
    )
    drivers: list[DriverPredictionOut]


class PredictionRunSummary(BaseModel):
    id: uuid.UUID
    model_version: str
    created_at: datetime
    grid_source: GridSource


class BacktestSeasonOut(BaseModel):
    season: int
    reset: bool = Field(description="First season of a new technical regulation cycle")
    brier_win: float
    brier_podium: float
    rank_corr: float = Field(description="Mean Spearman correlation, predicted vs actual order")
    n_races: int


class BacktestsOut(BaseModel):
    model_version: str
    created_at: datetime
    seasons: list[BacktestSeasonOut]


class PredictionCheckpointOut(BaseModel):
    n: int
    finishes: list[list[int]] = Field(
        description="Per driver, how many of the first n races they finished in each position"
    )
    retirements: list[int]


class SampleRaceOut(BaseModel):
    order: list[int] = Field(description="Indices into drivers, winner first, retirements last")
    retired: list[int]


class PredictionSimulationOut(BaseModel):
    """How a simulation built up. `published` is the stored run played again from its own seed;
    `scenario` is a new simulation with the reader's assumptions and is not a prediction."""

    run_id: uuid.UUID
    kind: Literal["published", "scenario"]
    model_version: str
    n: int
    seed: int
    rain_probability: float
    safety_car_rate: float
    reproduced: bool | None = Field(
        description="Whether playing the run again gave the published numbers; null for scenarios"
    )
    drivers: list[str]
    checkpoints: list[PredictionCheckpointOut]
    samples: list[SampleRaceOut] = Field(description="The first simulated races, in full")


class WhatIfOut(BaseModel):
    win_prob: float
    expected_position: float


class DriverExplanationOut(BaseModel):
    driver_ref: str
    team: float = Field(description="Car's part of average pace, against the field's average")
    driver: float
    grid: float
    pace: float = Field(description="team + driver + grid")
    spread: float = Field(description="Uncertainty of the rating, one standard deviation")
    base: WhatIfOut
    average_team: WhatIfOut
    average_driver: WhatIfOut
    no_grid: WhatIfOut
    races_seen: int


class ExplanationOut(BaseModel):
    run_id: uuid.UUID
    model_version: str
    n: int = Field(description="Simulated races behind each comparison")
    rain_probability: float
    overtaking_difficulty: float
    drivers: list[DriverExplanationOut]
