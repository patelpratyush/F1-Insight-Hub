"""Pure, seeded tyre strategy simulation and comparison."""

from f1_core.strategy.compare import (
    StrategyComparison,
    Verdict,
    compare_strategies,
    verdict,
)
from f1_core.strategy.laptime import StrategyParams, lap_time
from f1_core.strategy.rules import Stint, Strategy, StrategyError, validate_strategy
from f1_core.strategy.simulate import StrategyOutcome, simulate_strategy
from f1_core.strategy.tyres import Compound, TyreModel, default_tyre_models

__all__ = [
    "Compound",
    "Stint",
    "Strategy",
    "StrategyComparison",
    "StrategyError",
    "StrategyOutcome",
    "StrategyParams",
    "TyreModel",
    "Verdict",
    "compare_strategies",
    "default_tyre_models",
    "lap_time",
    "simulate_strategy",
    "validate_strategy",
    "verdict",
]
