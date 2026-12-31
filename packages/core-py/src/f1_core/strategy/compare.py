"""Rank strategies on identical simulated races (common random numbers).

Two plans are called equivalent when the gap between them is smaller than this model can tell apart:
under a tenth of a second over a race, or inside the sampling error of the simulation itself."""

from dataclasses import dataclass
from typing import Literal

import numpy as np

from f1_core.strategy.laptime import StrategyParams
from f1_core.strategy.rules import Strategy, validate_strategy
from f1_core.strategy.simulate import simulate_strategy

TIE_S = 1e-6  # totals this close in one race are the same time: only float rounding separates them
EQUIVALENT_S = 0.1  # over a whole race
SIGMAS = 2.0  # sampling error allowed before a gap counts
MIN_RACES = 100  # fewer simulated races than this can't support a verdict

Verdict = Literal["faster", "equivalent", "insufficient_data"]


@dataclass(frozen=True)
class StrategyComparison:
    index: int  # position in the input list
    mean_time_s: float
    p10_s: float
    p90_s: float
    win_prob_vs_best: float  # share of races where this strategy is fastest; a dead heat is shared
    delta_to_best_s: float  # mean time minus the best mean time
    equivalent_to_best: bool = False  # too close to the best one to call (true for the best itself)


def compare_strategies(
    params: StrategyParams, strategies: list[Strategy], n: int, seed: int
) -> list[StrategyComparison]:
    for s in strategies:
        validate_strategy(s, params.total_laps, params.wet)
    totals = np.stack([simulate_strategy(params, s, n, seed).total_s for s in strategies])
    level = totals <= totals.min(axis=0) + TIE_S
    wins = (level / level.sum(axis=0)).mean(axis=1)
    means = totals.mean(axis=1)
    p10, p90 = np.percentile(totals, [10, 90], axis=1)
    best = means.min()
    gaps = totals - totals[means.argmin()]  # race by race, so luck both plans share cancels out
    margin = np.maximum(EQUIVALENT_S, SIGMAS * gaps.std(axis=1) / np.sqrt(n))
    return sorted(
        (
            StrategyComparison(
                index=i,
                mean_time_s=float(means[i]),
                p10_s=float(p10[i]),
                p90_s=float(p90[i]),
                win_prob_vs_best=float(wins[i]),
                delta_to_best_s=float(means[i] - best),
                equivalent_to_best=bool(means[i] - best <= margin[i]),
            )
            for i in range(len(strategies))
        ),
        key=lambda c: (c.mean_time_s, c.index),
    )


def verdict(comparison: list[StrategyComparison], n: int) -> Verdict:
    """Whether the first (quickest) strategy really is faster than the next one."""
    if len(comparison) < 2 or n < MIN_RACES:
        return "insufficient_data"
    return "equivalent" if comparison[1].equivalent_to_best else "faster"
