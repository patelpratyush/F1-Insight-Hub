import numpy as np
import pytest
from f1_core.race_sim import NEUTRAL_TRACK
from f1_core.strategy import (
    Stint,
    Strategy,
    StrategyError,
    StrategyParams,
    default_tyre_models,
    simulate_strategy,
)
from f1_core.strategy.timeline import scale_wear, strategy_timeline

PARAMS = StrategyParams(total_laps=50, safety_car_probability=0, vsc_probability=0)
PLAN = Strategy([Stint("MEDIUM", 20), Stint("HARD", 30)])


def test_adds_up_to_the_simulations_average() -> None:
    line = strategy_timeline(PARAMS, PLAN)
    assert len(line.lap_time_s) == len(line.cumulative_s) == len(line.tyre_age) == 50
    assert line.cumulative_s[-1] == pytest.approx(sum(line.lap_time_s) + PARAMS.pit_loss_s)
    mean = float(np.mean(simulate_strategy(PARAMS, PLAN, 20_000, 1).total_s))
    assert line.cumulative_s[-1] == pytest.approx(mean, abs=0.1)


def test_tyre_age_restarts_and_the_stop_lands_on_its_lap() -> None:
    line = strategy_timeline(PARAMS, PLAN)
    assert line.tyre_age[19:22] == [19, 0, 1]
    assert [(s.lap, s.loss_s, s.under_safety_car) for s in line.stops] == [(20, 21.0, False)]
    assert line.cumulative_s[19] - line.cumulative_s[18] > 100  # lap and stop together


@pytest.mark.parametrize(("sc", "cheap"), [(16, False), (17, True), (20, True), (21, False)])
def test_a_safety_car_only_helps_a_stop_made_under_it(sc: int, cheap: bool) -> None:
    stop = strategy_timeline(PARAMS, PLAN, sc).stops[0]
    assert stop.under_safety_car is cheap
    assert stop.loss_s == pytest.approx(21.0 * (0.6 if cheap else 1))


def test_wear_scale() -> None:
    tyres = default_tyre_models(NEUTRAL_TRACK)
    hard = scale_wear(tyres, 2)["HARD"]
    assert hard.deg_per_lap_s == pytest.approx(2 * tyres["HARD"].deg_per_lap_s)
    assert hard.cliff_lap is not None and hard.cliff_lap < (tyres["HARD"].cliff_lap or 0)
    assert scale_wear(tyres, 2)["WET"].cliff_lap is None
    assert scale_wear(tyres, 1) == tyres


def test_rules_still_apply() -> None:
    with pytest.raises(StrategyError):
        strategy_timeline(PARAMS, Strategy([Stint("HARD", 50)]))
