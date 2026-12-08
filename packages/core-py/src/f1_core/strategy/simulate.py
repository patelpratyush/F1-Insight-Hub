"""Vectorised Monte Carlo of one strategy's race time."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from f1_core.strategy.laptime import StrategyParams, lap_time
from f1_core.strategy.rules import Strategy, validate_strategy

SC_LAPS = 4  # laps a safety car period lasts
VSC_LAPS = 2
SC_PIT_SAVING = 0.4  # a stop under SC costs 40% less time
VSC_PIT_SAVING = 0.2


@dataclass(frozen=True)
class StrategyOutcome:
    total_s: npt.NDArray[np.float64]  # (n,) race time per simulation
    pit_loss_s: npt.NDArray[np.float64]  # (n,) time lost in the pits per simulation


def simulate_strategy(
    params: StrategyParams, strategy: Strategy, n: int, seed: int
) -> StrategyOutcome:
    validate_strategy(strategy, params.total_laps, params.wet)
    laps = params.total_laps
    rng = np.random.Generator(np.random.PCG64(seed))
    # Race events are drawn first, so strategies run with the same seed share the same races.
    sc = rng.random(n) < params.safety_car_probability
    sc_start = rng.integers(1, laps + 1, n)
    vsc = rng.random(n) < params.vsc_probability
    vsc_start = rng.integers(1, laps + 1, n)
    noise = rng.standard_normal((n, laps)) * params.lap_noise_s

    plan = [(stint.compound, age) for stint in strategy.stints for age in range(stint.laps)]
    base = np.array(
        [lap_time(params, c, age, laps - lap - 1, 0.0) for lap, (c, age) in enumerate(plan)]
    )
    stop_laps = np.cumsum([stint.laps for stint in strategy.stints])[:-1]  # pit after these laps
    pit = params.pit_loss_s + rng.standard_normal((n, len(stop_laps))) * params.pit_time_sigma_s
    under_sc = (
        sc[:, None] & (stop_laps >= sc_start[:, None]) & (stop_laps < sc_start[:, None] + SC_LAPS)
    )
    under_vsc = (
        vsc[:, None]
        & (stop_laps >= vsc_start[:, None])
        & (stop_laps < vsc_start[:, None] + VSC_LAPS)
    )
    pit *= np.where(under_sc, 1 - SC_PIT_SAVING, np.where(under_vsc, 1 - VSC_PIT_SAVING, 1.0))
    pit_loss = pit.sum(axis=1)
    return StrategyOutcome(total_s=base.sum() + noise.sum(axis=1) + pit_loss, pit_loss_s=pit_loss)
