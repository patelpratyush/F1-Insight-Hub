from dataclasses import replace

import numpy as np
from f1_core.race_sim import TrackProfile
from f1_core.strategy import (
    Stint,
    Strategy,
    StrategyParams,
    default_tyre_models,
    simulate_strategy,
)
from hypothesis import given, settings
from hypothesis import strategies as st

PARAMS = StrategyParams(total_laps=57)
ONE_STOP = Strategy([Stint("MEDIUM", 27), Stint("HARD", 30)])
TWO_STOP = Strategy([Stint("MEDIUM", 19), Stint("HARD", 19), Stint("HARD", 19)])


def test_same_seed_same_outcome() -> None:
    a = simulate_strategy(replace(PARAMS, safety_car_probability=0.5), ONE_STOP, n=2000, seed=9)
    b = simulate_strategy(replace(PARAMS, safety_car_probability=0.5), ONE_STOP, n=2000, seed=9)
    c = simulate_strategy(replace(PARAMS, safety_car_probability=0.5), ONE_STOP, n=2000, seed=10)
    assert np.array_equal(a.total_s, b.total_s)
    assert not np.array_equal(a.total_s, c.total_s)
    assert a.total_s.shape == (2000,)


def test_two_stop_beats_one_stop_when_degradation_is_high() -> None:
    harsh = replace(PARAMS, tyres=default_tyre_models(TrackProfile(0.5, 0.5, deg_severity=1.0)))
    one = simulate_strategy(harsh, ONE_STOP, n=2000, seed=0).total_s.mean()
    two = simulate_strategy(harsh, TWO_STOP, n=2000, seed=0).total_s.mean()
    assert two < one


def test_one_stop_beats_two_stop_when_pit_loss_is_large() -> None:
    slow_pits = replace(PARAMS, pit_loss_s=35.0)
    one = simulate_strategy(slow_pits, ONE_STOP, n=2000, seed=0).total_s.mean()
    two = simulate_strategy(slow_pits, TWO_STOP, n=2000, seed=0).total_s.mean()
    assert one < two


def test_safety_car_reduces_expected_pit_loss() -> None:
    never = simulate_strategy(replace(PARAMS, safety_car_probability=0.0), TWO_STOP, 4000, 1)
    always = simulate_strategy(replace(PARAMS, safety_car_probability=1.0), TWO_STOP, 4000, 1)
    assert always.pit_loss_s.mean() < never.pit_loss_s.mean()
    assert abs(never.pit_loss_s.mean() - 2 * PARAMS.pit_loss_s) < 0.1


def test_no_stop_wet_race_has_no_pit_loss() -> None:
    wet = replace(PARAMS, wet=True)
    out = simulate_strategy(wet, Strategy([Stint("INTERMEDIATE", 57)]), n=100, seed=0)
    assert np.all(out.pit_loss_s == 0)


def test_sensitivity_small_pit_loss_change_small_time_change() -> None:
    a = simulate_strategy(PARAMS, TWO_STOP, 1000, 3).total_s.mean()
    b = simulate_strategy(replace(PARAMS, pit_loss_s=21.1), TWO_STOP, 1000, 3).total_s.mean()
    assert 0 < b - a < 0.25


@settings(max_examples=25, deadline=None)
@given(st.integers(40, 78))
def test_total_time_is_monotonic_in_laps(total_laps: int) -> None:
    def mean_time(laps: int) -> float:
        half = laps // 2
        s = Strategy([Stint("MEDIUM", half), Stint("HARD", laps - half)])
        return float(simulate_strategy(replace(PARAMS, total_laps=laps), s, 200, 0).total_s.mean())

    assert mean_time(total_laps + 1) > mean_time(total_laps)
