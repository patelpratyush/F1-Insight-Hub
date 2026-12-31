import uuid
from typing import Literal

from f1_core.strategy import Verdict
from pydantic import BaseModel, Field

from f1_api.schemas.ai import ExplanationSource, StrategyExplanation

Compound = Literal["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"]


class StintIn(BaseModel):
    compound: Compound
    laps: int = Field(ge=0, le=80)  # 0 is rejected by the sporting rules with a clear code


class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    stints: list[StintIn] = Field(min_length=1, max_length=10)


class StrategyInputs(BaseModel):
    season: int | None = Field(default=None, ge=1950, le=2100)
    round: int | None = Field(default=None, ge=1, le=40)
    total_laps: int = Field(ge=20, le=80)
    pit_loss_s: float = Field(ge=10, le=40)
    safety_car_probability: float = Field(ge=0, le=1)
    wet: bool = False
    tyre_wear: float = Field(
        default=1.0, ge=0.5, le=2, description="Multiplies the track's tyre wear"
    )
    fuel_effect_s: float = Field(
        default=0.03, ge=0, le=0.1, description="Seconds per lap for each lap of fuel on board"
    )
    strategies: list[StrategyIn] = Field(min_length=1, max_length=6)


class SimulateIn(StrategyInputs):
    n: int = Field(default=5000, ge=500, le=20_000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1, description="null = 0")


class TimelineIn(StrategyInputs):
    safety_car_lap: int | None = Field(
        default=None, ge=1, le=80, description="Puts a safety car on this lap; null = none"
    )


class StopOut(BaseModel):
    lap: int = Field(description="Pits at the end of this lap")
    loss_s: float
    under_safety_car: bool


class TimelineOut(BaseModel):
    name: str
    lap_time_s: list[float] = Field(description="Expected lap time, without pit loss")
    cumulative_s: list[float]
    tyre_age: list[int] = Field(description="Laps on the tyres at the start of each lap")
    stops: list[StopOut]


class TyreOut(BaseModel):
    compound: Compound
    base_delta_s: float
    deg_per_lap_s: float
    cliff_lap: int | None = Field(description="Tyre age after which pace falls away")


class TimelinesOut(BaseModel):
    """Expected race, lap by lap: a model estimate from the caller's assumptions."""

    strategies: list[TimelineOut]
    tyres: list[TyreOut]


class PitLossOut(BaseModel):
    """Measured from lap times: the two laps around a stop minus two normal ones."""

    median_s: float
    low_s: float = Field(description="A quarter of the stops cost less than this")
    high_s: float = Field(description="A quarter of the stops cost more than this")
    stops: int
    season: int = Field(description="The race here it was measured at")


class TrackDefaultsOut(BaseModel):
    """Starting values for a race's circuit. Wear and distance are editorial; pit loss is measured
    where we hold the lap times."""

    race_name: str
    circuit_ref: str | None
    laps: int | None = Field(description="Scheduled race length; null when not known")
    deg_severity: float
    known: bool = Field(description="False when the circuit has no profile and neutral is used")
    pit_loss: PitLossOut | None = Field(description="null when no race here could be measured")


class ComparisonOut(BaseModel):
    index: int = Field(description="Position of the strategy in the request")
    name: str
    mean_time_s: float
    p10_s: float
    p90_s: float
    win_prob_vs_best: float = Field(
        description="Share of simulations where this strategy is fastest; dead heats are shared"
    )
    delta_to_best_s: float
    equivalent_to_best: bool = Field(
        description="Too close to the quickest strategy for the model to separate them"
    )


class SimulationOut(BaseModel):
    id: uuid.UUID
    params_hash: str
    cached: bool
    verdict: Verdict = Field(
        description="Whether the first comparison really beats the second; insufficient_data when "
        "there is nothing to compare it with"
    )
    comparisons: list[ComparisonOut]
    explanation: StrategyExplanation
    explanation_source: ExplanationSource
