"""Deterministic lap time for one car on one lap."""

from dataclasses import dataclass, field

from f1_core.race_sim import NEUTRAL_TRACK
from f1_core.strategy.tyres import DRY_COMPOUNDS, Compound, TyreModel, default_tyre_models

CLIFF_S_PER_LAP = 0.5  # extra loss per lap beyond the cliff
WRONG_TYRE_PENALTY_S = 8.0  # slicks in the wet or wet tyres on a dry track


@dataclass(frozen=True)
class StrategyParams:
    total_laps: int
    base_lap_s: float = 90.0
    pit_loss_s: float = 21.0
    safety_car_probability: float = 0.3
    vsc_probability: float = 0.2
    wet: bool = False
    tyres: dict[Compound, TyreModel] = field(
        default_factory=lambda: default_tyre_models(NEUTRAL_TRACK)
    )
    fuel_effect_s: float = 0.03  # per lap of fuel still on board
    lap_noise_s: float = 0.25
    pit_time_sigma_s: float = 0.4


def lap_time(
    params: StrategyParams,
    compound: Compound,
    tyre_age: int,
    fuel_laps_remaining: int,
    traffic_penalty: float,
) -> float:
    tyre = params.tyres[compound]
    t = params.base_lap_s + tyre.base_delta_s + tyre.deg_per_lap_s * tyre_age
    if tyre.cliff_lap is not None and tyre_age > tyre.cliff_lap:
        t += CLIFF_S_PER_LAP * (tyre_age - tyre.cliff_lap)
    if params.wet == (compound in DRY_COMPOUNDS):
        t += WRONG_TYRE_PENALTY_S
    return t + params.fuel_effect_s * fuel_laps_remaining + traffic_penalty
