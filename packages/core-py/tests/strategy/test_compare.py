import pytest
from f1_core.strategy import Stint, Strategy, StrategyError, StrategyParams, compare_strategies

PARAMS = StrategyParams(total_laps=57, safety_car_probability=0.4)
STRATEGIES = [
    Strategy([Stint("SOFT", 10), Stint("SOFT", 10), Stint("MEDIUM", 37)]),
    Strategy([Stint("MEDIUM", 27), Stint("HARD", 30)]),
    Strategy([Stint("SOFT", 19), Stint("MEDIUM", 19), Stint("MEDIUM", 19)]),
]


def test_compare_sorted_by_mean_and_delta_zero_for_best() -> None:
    result = compare_strategies(PARAMS, STRATEGIES, n=2000, seed=0)
    means = [c.mean_time_s for c in result]
    assert means == sorted(means)
    assert result[0].delta_to_best_s == 0.0
    assert all(c.delta_to_best_s > 0 for c in result[1:])
    assert sum(c.win_prob_vs_best for c in result) == pytest.approx(1.0)
    for c in result:
        assert c.p10_s <= c.mean_time_s <= c.p90_s
    assert {c.index for c in result} == {0, 1, 2}


def test_compare_is_reproducible() -> None:
    assert compare_strategies(PARAMS, STRATEGIES, 500, 4) == compare_strategies(
        PARAMS, STRATEGIES, 500, 4
    )


def test_compare_validates_every_strategy() -> None:
    with pytest.raises(StrategyError):
        compare_strategies(PARAMS, [*STRATEGIES, Strategy([Stint("SOFT", 57)])], 100, 0)
