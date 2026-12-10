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
