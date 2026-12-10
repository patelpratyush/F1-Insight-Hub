import uuid
from typing import Literal

from pydantic import BaseModel, Field

from f1_api.schemas.ai import ExplanationSource, StrategyExplanation

Compound = Literal["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"]


class StintIn(BaseModel):
    compound: Compound
    laps: int = Field(ge=0, le=80)  # 0 is rejected by the sporting rules with a clear code


class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    stints: list[StintIn] = Field(min_length=1, max_length=10)


class SimulateIn(BaseModel):
    season: int | None = Field(default=None, ge=1950, le=2100)
    round: int | None = Field(default=None, ge=1, le=40)
    total_laps: int = Field(ge=20, le=80)
    pit_loss_s: float = Field(ge=10, le=40)
    safety_car_probability: float = Field(ge=0, le=1)
    wet: bool = False
    strategies: list[StrategyIn] = Field(min_length=1, max_length=6)
    n: int = Field(default=5000, ge=500, le=20_000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1, description="null = 0")


class ComparisonOut(BaseModel):
    index: int = Field(description="Position of the strategy in the request")
    name: str
    mean_time_s: float
    p10_s: float
    p90_s: float
    win_prob_vs_best: float = Field(
        description="Share of simulations where this strategy is fastest of the set"
    )
    delta_to_best_s: float


class SimulationOut(BaseModel):
    id: uuid.UUID
    params_hash: str
    cached: bool
    comparisons: list[ComparisonOut]
    explanation: StrategyExplanation
    explanation_source: ExplanationSource
