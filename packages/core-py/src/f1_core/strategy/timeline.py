"""One strategy lap by lap, without the luck: the same lap times the Monte Carlo adds noise to."""

from dataclasses import dataclass, replace

from f1_core.strategy.laptime import StrategyParams, lap_time
from f1_core.strategy.rules import Strategy, validate_strategy
from f1_core.strategy.simulate import SC_LAPS, SC_PIT_SAVING
from f1_core.strategy.tyres import Compound, TyreModel


@dataclass(frozen=True)
class Stop:
    lap: int  # pits at the end of this lap
    loss_s: float
    under_safety_car: bool


@dataclass(frozen=True)
class StrategyTimeline:
    lap_time_s: list[float]  # without time lost in the pits
    cumulative_s: list[float]  # race time at the end of each lap, pit loss included
    tyre_age: list[int]  # laps already on the tyres at the start of each lap
    stops: list[Stop]


def scale_wear(tyres: dict[Compound, TyreModel], factor: float) -> dict[Compound, TyreModel]:
    """Tyres that wear `factor` times as fast and reach their cliff that much sooner."""
    return {
        c: replace(
            t,
            deg_per_lap_s=t.deg_per_lap_s * factor,
            cliff_lap=None if t.cliff_lap is None else max(1, round(t.cliff_lap / factor)),
        )
        for c, t in tyres.items()
    }


def strategy_timeline(
    params: StrategyParams, strategy: Strategy, safety_car_lap: int | None = None
) -> StrategyTimeline:
    """`safety_car_lap` puts one safety car at a lap of the reader's choosing. As in the Monte Carlo
    it only makes a stop cheaper; the slow laps behind it cost every strategy the same."""
    validate_strategy(strategy, params.total_laps, params.wet)
    ages = [age for stint in strategy.stints for age in range(stint.laps)]
    compounds = [stint.compound for stint in strategy.stints for _ in range(stint.laps)]
    times = [
        lap_time(params, c, age, params.total_laps - i - 1, 0.0)
        for i, (c, age) in enumerate(zip(compounds, ages, strict=True))
    ]
    stops: dict[int, Stop] = {}
    lap = 0
    for stint in strategy.stints[:-1]:
        lap += stint.laps
        neutral = safety_car_lap is not None and safety_car_lap <= lap < safety_car_lap + SC_LAPS
        stops[lap] = Stop(lap, params.pit_loss_s * (1 - SC_PIT_SAVING * neutral), neutral)
    total, cumulative = 0.0, []
    for i, t in enumerate(times, start=1):
        total += t + (stops[i].loss_s if i in stops else 0.0)
        cumulative.append(total)
    return StrategyTimeline(times, cumulative, ages, list(stops.values()))
