import pytest
from f1_core.fantasy.budget import Prices, TeamError, validate_team
from f1_core.fantasy.rules import TeamPicks

PRICES = Prices(
    drivers={"d1": 150, "d2": 150, "d3": 150, "d4": 150, "d5": 150, "d6": 151},
    constructors={"c1": 125, "c2": 125, "c3": 80},
)
OK = TeamPicks(("d1", "d2", "d3", "d4", "d5"), ("c1", "c2"), "d1")


def team(
    drivers: tuple[str, ...], constructors: tuple[str, ...] = ("c1", "c2"), captain: str = "d1"
) -> TeamPicks:
    return TeamPicks(drivers, constructors, captain)


drivers4 = team(("d1", "d2", "d3", "d4"))
dupe_driver = team(("d1", "d2", "d3", "d4", "d4"))
dupe_constructor = team(("d1", "d2", "d3", "d4", "d5"), ("c1", "c1"))
over_budget = team(("d1", "d2", "d3", "d4", "d6"))
captain_outside = team(("d1", "d2", "d3", "d4", "d5"), captain="d6")
one_constructor = team(("d1", "d2", "d3", "d4", "d5"), ("c1",))
unknown_driver = team(("d1", "d2", "d3", "d4", "zz"))
unknown_constructor = team(("d1", "d2", "d3", "d4", "d5"), ("c1", "zz"))


@pytest.mark.parametrize(
    "picks,code",
    [
        (drivers4, "WRONG_DRIVER_COUNT"),
        (dupe_driver, "DUPLICATE_PICK"),
        (dupe_constructor, "DUPLICATE_PICK"),
        (over_budget, "OVER_BUDGET"),
        (captain_outside, "CAPTAIN_NOT_IN_TEAM"),
        (one_constructor, "WRONG_CONSTRUCTOR_COUNT"),
        (unknown_driver, "UNKNOWN_DRIVER"),
        (unknown_constructor, "UNKNOWN_CONSTRUCTOR"),
    ],
)
def test_validate_team_errors(picks: TeamPicks, code: str) -> None:
    with pytest.raises(TeamError) as exc:
        validate_team(picks, PRICES)
    assert exc.value.code == code
    assert exc.value.message


def test_exactly_at_budget_is_valid() -> None:
    validate_team(OK, PRICES)  # 5 * 150 + 2 * 125 == 1000


def test_budget_parameter_is_respected() -> None:
    with pytest.raises(TeamError) as exc:
        validate_team(OK, PRICES, budget=999)
    assert exc.value.code == "OVER_BUDGET"
    validate_team(over_budget, PRICES, budget=1001)


def test_team_cost_sums_current_prices() -> None:
    assert PRICES.cost(OK) == 1000
