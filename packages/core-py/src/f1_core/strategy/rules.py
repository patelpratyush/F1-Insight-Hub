"""Strategy shape and the sporting rules it must follow."""

from dataclasses import dataclass

from f1_core.strategy.tyres import DRY_COMPOUNDS, Compound

MAX_STOPS = 5


@dataclass(frozen=True)
class Stint:
    compound: Compound
    laps: int


@dataclass(frozen=True)
class Strategy:
    stints: list[Stint]


class StrategyError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_strategy(s: Strategy, total_laps: int, wet: bool) -> None:
    for i, stint in enumerate(s.stints, start=1):
        if stint.laps < 1:
            raise StrategyError(
                "EMPTY_STINT",
                f"Stint {i} must be at least one lap (no pit stop on lap 0 or on the last lap).",
            )
    stops = len(s.stints) - 1
    if stops > MAX_STOPS:
        raise StrategyError("TOO_MANY_STOPS", f"{stops} pit stops; at most {MAX_STOPS} allowed.")
    laps = sum(stint.laps for stint in s.stints)
    if laps != total_laps:
        raise StrategyError(
            "LAP_COUNT_MISMATCH", f"Stints cover {laps} laps but the race is {total_laps} laps."
        )
    dry_used = {stint.compound for stint in s.stints} & DRY_COMPOUNDS
    if not wet and len(dry_used) < 2:
        raise StrategyError(
            "NEEDS_TWO_COMPOUNDS", "A dry race must use at least two different dry compounds."
        )
