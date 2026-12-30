import pytest
from f1_core.strategy import (
    Stint,
    Strategy,
    StrategyError,
    StrategyParams,
    compare_strategies,
    verdict,
)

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


def test_identical_strategies_share_every_dead_heat() -> None:
    same = STRATEGIES[1]
    result = compare_strategies(PARAMS, [same, same], n=500, seed=3)
    assert [c.win_prob_vs_best for c in result] == [0.5, 0.5]
    assert all(c.equivalent_to_best and c.delta_to_best_s == 0 for c in result)
    assert verdict(result, 500) == "equivalent"


def test_a_twin_of_the_best_does_not_take_wins_from_a_slower_plan() -> None:
    alone = compare_strategies(PARAMS, [STRATEGIES[1], STRATEGIES[0]], n=1000, seed=3)
    slow = next(c for c in alone if c.index == 1)
    twins = compare_strategies(PARAMS, [STRATEGIES[1], STRATEGIES[1], STRATEGIES[0]], 1000, 3)
    assert next(c for c in twins if c.index == 2).win_prob_vs_best == slow.win_prob_vs_best
    assert sum(c.win_prob_vs_best for c in twins) == pytest.approx(1.0)


def test_a_gap_inside_the_sampling_error_is_no_win() -> None:
    # The same tyres in the other order: equal pace, and only the timing of the stop differs.
    a = Strategy([Stint("MEDIUM", 28), Stint("HARD", 29)])
    b = Strategy([Stint("HARD", 29), Stint("MEDIUM", 28)])
    result = compare_strategies(PARAMS, [a, b], n=500, seed=1)
    assert result[1].delta_to_best_s > 0
    assert verdict(result, 500) == "equivalent"


def test_a_clear_gap_has_a_winner_and_one_plan_has_no_verdict() -> None:
    result = compare_strategies(PARAMS, STRATEGIES[:2], n=2000, seed=0)
    assert result[1].equivalent_to_best is False
    assert verdict(result, 2000) == "faster"
    assert verdict(result[:1], 2000) == "insufficient_data"
    assert verdict(result, 20) == "insufficient_data"
