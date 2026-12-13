from f1_core.fantasy.rules import ScoringRules, TeamPicks
from f1_core.fantasy.scoring import (
    DriverRaceResult,
    Status,
    score_constructor,
    score_driver,
    score_team,
)

RULES = ScoringRules(version=1)


def res(
    driver: str = "d1",
    team: str = "t1",
    *,
    grid: int | None = None,
    position: int | None = None,
    status: Status = "finished",
    fastest_lap: bool = False,
    quali: int | None = None,
    sprint: int | None = None,
) -> DriverRaceResult:
    return DriverRaceResult(
        driver_ref=driver,
        team_ref=team,
        grid=grid,
        position=position,
        status=status,
        fastest_lap=fastest_lap,
        quali_position=quali,
        sprint_position=sprint,
    )


def test_default_rules_match_published_tables() -> None:
    assert RULES.race_points == (25, 18, 15, 12, 10, 8, 6, 4, 2, 1)
    assert RULES.qualifying_points == (10, 9, 8, 7, 6, 5, 4, 3, 2, 1)
    assert RULES.sprint_points == (8, 7, 6, 5, 4, 3, 2, 1)
    assert RULES.position_lost == -1
    assert RULES.captain_multiplier == 2


def test_winner_from_pole_scores_race_plus_quali_no_position_change() -> None:
    assert score_driver(res(grid=1, position=1, quali=1), RULES, False) == 25 + 10


def test_position_gain_and_loss_use_grid_vs_finish() -> None:
    assert score_driver(res(grid=10, position=5), RULES, False) == 10 + 5
    assert score_driver(res(grid=1, position=2), RULES, False) == 18 - 1


def test_losing_three_places_subtracts_three() -> None:
    assert score_driver(res(grid=2, position=5), RULES, False) == 10 - 3


def test_pit_lane_start_has_no_position_change() -> None:
    assert score_driver(res(grid=None, position=8), RULES, False) == 4


def test_dnf_scores_negative_and_dns_zero() -> None:
    assert score_driver(res(status="dnf", grid=3, fastest_lap=True), RULES, False) == -10
    assert score_driver(res(status="dns", grid=3), RULES, False) == 0
    # Qualifying already happened, so a DNS keeps its qualifying points.
    assert score_driver(res(status="dns", quali=5), RULES, False) == 6


def test_dsq_scores_zero_race_points_and_no_fastest_lap() -> None:
    r = res(status="dsq", grid=1, position=1, fastest_lap=True, quali=1, sprint=1)
    assert score_driver(r, RULES, False) == 0
    assert score_driver(r, RULES, True) == 0


def test_fastest_lap_bonus_only_for_classified_in_top_10() -> None:
    assert score_driver(res(position=10, fastest_lap=True), RULES, False) == 1 + 5
    assert score_driver(res(position=11, fastest_lap=True), RULES, False) == 0


def test_captain_doubles_driver_total() -> None:
    assert score_driver(res(grid=1, position=1, quali=1), RULES, True) == 70
    assert score_driver(res(status="dnf"), RULES, True) == -20
    assert score_driver(res(status="dns", quali=1), RULES, True) == 20


def test_constructor_bonus_when_both_cars_score() -> None:
    both = [res("a", "t1", grid=1, position=1), res("b", "t1", grid=2, position=2)]
    assert score_constructor("t1", both, RULES) == 25 + 18 + 5
    one = [res("a", "t1", grid=1, position=1), res("b", "t1", grid=11, position=11)]
    assert score_constructor("t1", one, RULES) == 25
    crash = [res("a", "t1", grid=1, position=1), res("b", "t1", status="dnf")]
    assert score_constructor("t1", crash, RULES) == 25 - 10


def test_constructor_ignores_other_teams_and_unknown_team_scores_zero() -> None:
    results = [res("a", "t1", grid=1, position=1), res("b", "t2", grid=2, position=2)]
    assert score_constructor("t1", results, RULES) == 25
    assert score_constructor("nobody", results, RULES) == 0


def test_sprint_points_added_on_sprint_weekends_only() -> None:
    assert score_driver(res(grid=1, position=1, sprint=1), RULES, False) == 25 + 8
    assert score_driver(res(grid=1, position=1, sprint=9), RULES, False) == 25
    assert score_driver(res(grid=1, position=1), RULES, False) == 25


def test_score_team_breakdown_sums_and_missing_driver_scores_zero() -> None:
    results = [
        res("d1", "t1", grid=1, position=1, quali=1),  # 35, captain -> 70
        res("d2", "t1", grid=2, position=2, quali=2),  # 18 + 9 = 27
        res("d3", "t2", grid=3, position=3),  # 15
        res("d4", "t2", status="dnf"),  # -10
        res("d5", "t3", status="dns"),  # 0
    ]
    picks = TeamPicks(
        driver_refs=("d1", "d2", "d3", "d4", "replaced"),
        constructor_refs=("t1", "t2"),
        captain_ref="d1",
    )
    b = score_team(picks, results, RULES)
    assert b.by_pick == {
        "d1": 70,
        "d2": 27,
        "d3": 15,
        "d4": -10,
        "replaced": 0,
        "t1": 35 + 27 + 5,
        "t2": 15 - 10,
    }
    assert b.total == sum(b.by_pick.values())
