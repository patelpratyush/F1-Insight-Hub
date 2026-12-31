"""Deterministic explanation built only from the simulation numbers (no network)."""

from typing import Any

from f1_core.strategy import StrategyComparison

from f1_api.schemas.ai import StrategyExplanation


def label(c: StrategyComparison) -> str:
    """Strategies are named by input position; user-given names never reach the AI prompt."""
    return f"Strategy {c.index + 1}"


def strategy_stints(context: dict[str, Any], c: StrategyComparison) -> list[dict[str, Any]]:
    plan: list[list[dict[str, Any]]] = context.get("strategies", [])
    return plan[c.index] if c.index < len(plan) else []


def risks_of(best: StrategyComparison, context: dict[str, Any]) -> list[str]:
    risks = [f"Race-to-race spread of {best.p90_s - best.p10_s:.1f} s (10th to 90th percentile)."]
    if context.get("safety_car_probability", 0) > 0:
        risks.append("A safety car can make an extra stop cheaper and reorder strategies.")
    return risks


def _level(
    level: list[StrategyComparison],
    comparison: list[StrategyComparison],
    risks: list[str],
) -> StrategyExplanation:
    """The quickest plans can't be told apart, so none of them is called the winner."""
    labels = sorted((label(c) for c in level), key=lambda s: int(s.split()[-1]))
    names = f"{', '.join(labels[:-1])} and {labels[-1]}"
    gap = max(c.delta_to_best_s for c in level)
    reasons = [
        f"{names} finish within {gap:.1f} s of each other on average, less than the model can tell "
        "apart."
        if gap >= 0.05
        else f"{names} take the same time on average."
    ]
    if rest := next((c for c in comparison if not c.equivalent_to_best), None):
        reasons.append(f"{label(rest)} is {rest.delta_to_best_s:.1f} s slower on average.")
    else:
        reasons.append("Neither wins clearly more of the simulated races than the other.")
    return StrategyExplanation(
        headline=f"{names} are equally quick",
        reasons=reasons,
        risks=risks,
        recommendation="Choose on track position and tyres left, which this model leaves out.",
    )


def _alone(only: StrategyComparison, context: dict[str, Any]) -> StrategyExplanation:
    """One plan can't be the fastest of anything."""
    stops = len(strategy_stints(context, only)) - 1
    minutes, seconds = divmod(only.mean_time_s, 60)
    plan = f" with {stops} stop{'' if stops == 1 else 's'}" if stops >= 0 else ""
    return StrategyExplanation(
        headline=f"{label(only)}{plan}, nothing to compare it with yet",
        reasons=[
            f"It takes {int(minutes)} min {seconds:.1f} s on average.",
            "With one strategy there is nothing for it to be quicker or slower than.",
        ],
        risks=risks_of(only, context),
        recommendation="Add a second strategy to see which is quicker.",
    )


def explain(comparison: list[StrategyComparison], context: dict[str, Any]) -> StrategyExplanation:
    best = comparison[0]
    if len(comparison) == 1:
        return _alone(best, context)
    stints = strategy_stints(context, best)
    shape = " - ".join(f"{s['compound'].title()} {int(s['laps'])}" for s in stints)
    stops = len(stints) - 1
    reasons = [
        f"{label(best)} ({shape or 'as entered'}) has the lowest mean race time.",
        f"It is fastest in {best.win_prob_vs_best:.0%} of simulations.",
    ]
    level = [c for c in comparison if c.equivalent_to_best]
    if len(level) > 1:
        return _level(level, comparison, risks_of(best, context))
    runner_up = comparison[1]
    reasons.append(f"{label(runner_up)} is {runner_up.delta_to_best_s:.1f} s slower on average.")
    headline = f"{label(best)} is fastest"
    if stints:
        headline += f" with {stops} stop{'' if stops == 1 else 's'}"
    return StrategyExplanation(
        headline=headline,
        reasons=reasons,
        risks=risks_of(best, context),
        recommendation=f"Run {label(best)}; review the risks before committing.",
    )
