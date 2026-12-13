from f1_core.fantasy.rules import ScoringRules, TeamPicks
from f1_core.fantasy.scoring import DriverRaceResult, score_driver, score_team
from hypothesis import given
from hypothesis import strategies as st

RULES = ScoringRules(version=1)
pos = st.one_of(st.none(), st.integers(min_value=1, max_value=22))


@st.composite
def driver_results(draw: st.DrawFn) -> DriverRaceResult:
    return DriverRaceResult(
        driver_ref=draw(st.sampled_from([f"d{i}" for i in range(30)])),
        team_ref=draw(st.sampled_from(["t1", "t2", "t3", "t4"])),
        grid=draw(pos),
        position=draw(pos),
        status=draw(st.sampled_from(["finished", "dnf", "dns", "dsq"])),
        fastest_lap=draw(st.booleans()),
        quali_position=draw(pos),
        sprint_position=draw(pos),
    )


results_lists = st.lists(
    driver_results(), min_size=5, max_size=22, unique_by=lambda r: r.driver_ref
)


@given(data=st.data(), results=results_lists)
def test_scoring_is_deterministic_and_order_independent(
    data: st.DataObject, results: list[DriverRaceResult]
) -> None:
    refs = [r.driver_ref for r in results]
    picks = TeamPicks(tuple(refs[:5]), ("t1", "t2"), refs[0])
    first = score_team(picks, results, RULES)
    shuffled = data.draw(st.permutations(results))
    assert score_team(picks, shuffled, RULES) == first
    assert score_team(picks, results, RULES) == first
    assert first.total == sum(first.by_pick.values())


@given(results=results_lists)
def test_captain_never_scores_less_than_non_captain_when_total_nonnegative(
    results: list[DriverRaceResult],
) -> None:
    for r in results:
        base = score_driver(r, RULES, False)
        if base >= 0:
            assert score_driver(r, RULES, True) >= base
