"""Score drivers, constructors and whole teams for one race weekend."""

from dataclasses import dataclass
from typing import Literal

from f1_core.fantasy.rules import ScoringRules, TeamPicks

Status = Literal["finished", "dnf", "dns", "dsq"]


@dataclass(frozen=True)
class DriverRaceResult:
    driver_ref: str
    team_ref: str
    grid: int | None  # None: pit-lane start or unknown
    position: int | None
    status: Status
    fastest_lap: bool
    quali_position: int | None
    sprint_position: int | None  # None on non-sprint weekends


@dataclass(frozen=True)
class ScoreBreakdown:
    total: int
    by_pick: dict[str, int]


def _table(points: tuple[int, ...], position: int | None) -> int:
    return points[position - 1] if position is not None and 1 <= position <= len(points) else 0


def score_driver(r: DriverRaceResult, rules: ScoringRules, is_captain: bool) -> int:
    if r.status == "dsq":
        return 0
    total = _table(rules.qualifying_points, r.quali_position)
    total += _table(rules.sprint_points, r.sprint_position)
    if r.status == "dns":
        total += rules.dns
    elif r.status == "dnf":
        total += rules.dnf
    elif r.position is not None:
        total += _table(rules.race_points, r.position)
        if r.grid is not None:
            moved = r.grid - r.position
            # position_lost is stored negative, so a lost place subtracts.
            total += moved * (rules.position_gained if moved > 0 else -rules.position_lost)
        if r.fastest_lap and r.position <= 10:
            total += rules.fastest_lap
    return total * (rules.captain_multiplier if is_captain else 1)


def _in_points(r: DriverRaceResult, rules: ScoringRules) -> bool:
    return r.status == "finished" and _table(rules.race_points, r.position) > 0


def score_constructor(team_ref: str, results: list[DriverRaceResult], rules: ScoringRules) -> int:
    cars = [r for r in results if r.team_ref == team_ref]
    total = sum(score_driver(r, rules, False) for r in cars)
    if len(cars) >= 2 and all(_in_points(r, rules) for r in cars):
        total += rules.constructor_both_points_bonus
    return total


def score_team(
    picks: TeamPicks, results: list[DriverRaceResult], rules: ScoringRules
) -> ScoreBreakdown:
    by_driver = {r.driver_ref: r for r in results}
    by_pick: dict[str, int] = {}
    for ref in picks.driver_refs:
        r = by_driver.get(ref)  # a replaced driver who did not take part scores 0
        by_pick[ref] = score_driver(r, rules, ref == picks.captain_ref) if r else 0
    for ref in picks.constructor_refs:
        by_pick[ref] = score_constructor(ref, results, rules)
    return ScoreBreakdown(total=sum(by_pick.values()), by_pick=by_pick)
