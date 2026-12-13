from f1_core.fantasy.budget import Prices
from f1_core.fantasy.pricing import (
    CONSTRUCTOR_BOUNDS,
    DRIVER_BOUNDS,
    MAX_MOVE,
    initial_prices,
    update_prices,
)
from f1_core.fantasy.rules import BUDGET, CONSTRUCTOR_COUNT, DRIVER_COUNT, ScoringRules
from hypothesis import given
from hypothesis import strategies as st

RULES = ScoringRules(version=1)
mu = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False)
driver_refs = st.lists(st.sampled_from([f"d{i}" for i in range(30)]), min_size=5, unique=True)
team_refs = st.lists(st.sampled_from([f"t{i}" for i in range(12)]), min_size=2, unique=True)


@st.composite
def fields(draw: st.DrawFn) -> tuple[dict[str, float], list[str], list[str]]:
    drivers = draw(driver_refs)
    teams = draw(team_refs)
    # Some refs have no strength yet (rookies, new teams).
    rated = draw(st.lists(st.sampled_from(drivers + teams), unique=True))
    return {r: draw(mu) for r in rated}, drivers, teams


def in_bounds(p: Prices) -> bool:
    return all(DRIVER_BOUNDS[0] <= v <= DRIVER_BOUNDS[1] for v in p.drivers.values()) and all(
        CONSTRUCTOR_BOUNDS[0] <= v <= CONSTRUCTOR_BOUNDS[1] for v in p.constructors.values()
    )


def test_strongest_gets_max_and_weakest_gets_min() -> None:
    p = initial_prices(
        {"a": 30.0, "b": 20.0, "c": 10.0, "x": 5.0, "y": 1.0}, ["a", "b", "c"], ["x", "y"]
    )
    assert p.drivers == {"a": 300, "b": 175, "c": 50}
    assert p.constructors == {"x": 300, "y": 80}


def test_unknown_or_new_driver_gets_median_price() -> None:
    p = initial_prices({"a": 30.0, "b": 20.0, "c": 10.0}, ["a", "b", "c", "rookie"], ["new"])
    assert p.drivers["rookie"] == 175
    assert p.constructors["new"] == (CONSTRUCTOR_BOUNDS[0] + CONSTRUCTOR_BOUNDS[1]) // 2


def test_equal_strengths_get_equal_prices() -> None:
    p = initial_prices({"a": 1.0, "b": 1.0}, ["a", "b"], [])
    assert p.drivers["a"] == p.drivers["b"]


@given(fields())
def test_initial_prices_are_bounded_complete_and_deterministic(
    f: tuple[dict[str, float], list[str], list[str]],
) -> None:
    strengths, drivers, teams = f
    p = initial_prices(strengths, drivers, teams)
    assert set(p.drivers) == set(drivers) and set(p.constructors) == set(teams)
    assert in_bounds(p)
    assert initial_prices(strengths, list(reversed(drivers)), list(reversed(teams))) == p


@given(fields())
def test_stronger_never_costs_less(f: tuple[dict[str, float], list[str], list[str]]) -> None:
    strengths, drivers, teams = f
    p = initial_prices(strengths, drivers, teams)
    rated = [d for d in drivers if d in strengths]
    for a in rated:
        for b in rated:
            if strengths[a] > strengths[b]:
                assert p.drivers[a] >= p.drivers[b]


@given(fields())
def test_top_heavy_team_cannot_fit_the_budget(
    f: tuple[dict[str, float], list[str], list[str]],
) -> None:
    p = initial_prices(*f)
    stars = sorted(p.drivers.values(), reverse=True)[:DRIVER_COUNT]
    star_teams = sorted(p.constructors.values(), reverse=True)[:CONSTRUCTOR_COUNT]
    assert sum(stars) + sum(star_teams) > BUDGET


def test_update_moves_towards_points_target_by_at_most_max_move() -> None:
    prices = Prices(drivers={"hot": 100, "cold": 200, "idle": 150}, constructors={"t": 150})
    new = update_prices(prices, {"hot": 40.0, "cold": 0.0, "t": 70.0}, RULES)
    assert new.drivers == {"hot": 105, "cold": 195, "idle": 150}
    assert new.constructors == {"t": 155}


def test_update_stops_at_target() -> None:
    # 17.5 points is half of the 35-point scale, so the target is the bounds' midpoint.
    prices = Prices(drivers={"a": 173, "b": 177}, constructors={})
    new = update_prices(prices, {"a": 17.5, "b": 17.5}, RULES)
    assert new.drivers == {"a": 175, "b": 175}


@given(
    prices=st.dictionaries(
        st.sampled_from([f"d{i}" for i in range(20)]),
        st.integers(min_value=DRIVER_BOUNDS[0], max_value=DRIVER_BOUNDS[1]),
    ),
    points=st.dictionaries(
        st.sampled_from([f"d{i}" for i in range(25)]),
        st.floats(min_value=-50, max_value=500, allow_nan=False),
    ),
)
def test_update_is_bounded_and_moves_at_most_max_move(
    prices: dict[str, int], points: dict[str, float]
) -> None:
    before = Prices(drivers=prices, constructors={})
    after = update_prices(before, points, RULES)
    assert set(after.drivers) == set(prices)
    assert in_bounds(after)
    assert all(abs(after.drivers[r] - prices[r]) <= MAX_MOVE for r in prices)
    assert update_prices(before, points, RULES) == after
