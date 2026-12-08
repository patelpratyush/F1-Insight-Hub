"""Versioned scoring rules and the shape of a team's picks."""

from dataclasses import dataclass

DRIVER_COUNT = 5
CONSTRUCTOR_COUNT = 2
BUDGET = 1000  # tenths of a million: 100.0M


@dataclass(frozen=True)
class ScoringRules:
    version: int
    race_points: tuple[int, ...] = (25, 18, 15, 12, 10, 8, 6, 4, 2, 1)
    qualifying_points: tuple[int, ...] = (10, 9, 8, 7, 6, 5, 4, 3, 2, 1)
    position_gained: int = 1
    position_lost: int = -1
    fastest_lap: int = 5
    dnf: int = -10
    dns: int = 0
    sprint_points: tuple[int, ...] = (8, 7, 6, 5, 4, 3, 2, 1)
    constructor_both_points_bonus: int = 5
    captain_multiplier: int = 2


@dataclass(frozen=True)
class TeamPicks:
    driver_refs: tuple[str, ...]
    constructor_refs: tuple[str, ...]
    captain_ref: str
