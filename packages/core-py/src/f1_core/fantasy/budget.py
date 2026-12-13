"""Team validation against current prices (integer tenths of a million)."""

from collections.abc import Iterable
from dataclasses import dataclass

from f1_core.fantasy.rules import BUDGET, CONSTRUCTOR_COUNT, DRIVER_COUNT, TeamPicks


@dataclass(frozen=True)
class Prices:
    drivers: dict[str, int]
    constructors: dict[str, int]

    def cost(self, picks: TeamPicks) -> int:
        return sum(self.drivers[d] for d in picks.driver_refs) + sum(
            self.constructors[c] for c in picks.constructor_refs
        )


class TeamError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _unknown(refs: Iterable[str], known: dict[str, int]) -> list[str]:
    return [r for r in refs if r not in known]


def validate_team(picks: TeamPicks, prices: Prices, budget: int = BUDGET) -> None:
    if len(picks.driver_refs) != DRIVER_COUNT:
        raise TeamError("WRONG_DRIVER_COUNT", f"Pick exactly {DRIVER_COUNT} drivers.")
    if len(picks.constructor_refs) != CONSTRUCTOR_COUNT:
        raise TeamError(
            "WRONG_CONSTRUCTOR_COUNT", f"Pick exactly {CONSTRUCTOR_COUNT} constructors."
        )
    unique = len({*picks.driver_refs}) + len({*picks.constructor_refs})
    if unique != DRIVER_COUNT + CONSTRUCTOR_COUNT:
        raise TeamError("DUPLICATE_PICK", "Each driver and constructor can be picked once.")
    if bad := _unknown(picks.driver_refs, prices.drivers):
        raise TeamError("UNKNOWN_DRIVER", f"Unknown driver: {bad[0]}.")
    if bad := _unknown(picks.constructor_refs, prices.constructors):
        raise TeamError("UNKNOWN_CONSTRUCTOR", f"Unknown constructor: {bad[0]}.")
    if picks.captain_ref not in picks.driver_refs:
        raise TeamError("CAPTAIN_NOT_IN_TEAM", "The captain must be one of your drivers.")
    if (cost := prices.cost(picks)) > budget:
        raise TeamError(
            "OVER_BUDGET", f"Team costs {cost / 10:.1f}M, over the {budget / 10:.1f}M budget."
        )
