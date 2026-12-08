"""Rank strategies on identical simulated races (common random numbers)."""

from dataclasses import dataclass

import numpy as np

from f1_core.strategy.laptime import StrategyParams
from f1_core.strategy.rules import Strategy, validate_strategy
from f1_core.strategy.simulate import simulate_strategy


@dataclass(frozen=True)
class StrategyComparison:
    index: int  # position in the input list
    mean_time_s: float
    p10_s: float
    p90_s: float
    win_prob_vs_best: float  # share of simulations where this strategy is the fastest
    delta_to_best_s: float  # mean time minus the best mean time


def compare_strategies(
    params: StrategyParams, strategies: list[Strategy], n: int, seed: int
) -> list[StrategyComparison]:
    for s in strategies:
        validate_strategy(s, params.total_laps, params.wet)
    totals = np.stack([simulate_strategy(params, s, n, seed).total_s for s in strategies])
    wins = np.bincount(totals.argmin(axis=0), minlength=len(strategies)) / n
    means = totals.mean(axis=1)
    p10, p90 = np.percentile(totals, [10, 90], axis=1)
    best = means.min()
    return sorted(
        (
            StrategyComparison(
                index=i,
                mean_time_s=float(means[i]),
                p10_s=float(p10[i]),
                p90_s=float(p90[i]),
                win_prob_vs_best=float(wins[i]),
                delta_to_best_s=float(means[i] - best),
            )
            for i in range(len(strategies))
        ),
        key=lambda c: (c.mean_time_s, c.index),
    )
