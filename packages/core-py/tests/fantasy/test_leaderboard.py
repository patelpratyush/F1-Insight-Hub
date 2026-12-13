import random
from datetime import UTC, datetime, timedelta

from f1_core.fantasy.leaderboard import TeamTotals, rank, trends
from hypothesis import given
from hypothesis import strategies as st

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def team(tid: str, per_race: dict[int, int], minutes: int = 0) -> TeamTotals:
    return TeamTotals(tid, f"Team {tid}", T0 + timedelta(minutes=minutes), per_race)


def order(entries: list[TeamTotals]) -> list[tuple[int, str]]:
    return [(r.rank, r.team_id) for r in rank(entries)]


def test_sorted_by_total() -> None:
    got = rank([team("a", {1: 10}), team("b", {1: 30}), team("c", {1: 20})])
    assert [(r.rank, r.team_id, r.total) for r in got] == [(1, "b", 30), (2, "c", 20), (3, "a", 10)]


def test_tie_broken_by_wins_then_best_round_then_creation_time() -> None:
    # a and b both total 30; a won round 1 (top score), b won nothing.
    wins = [team("b", {1: 10, 2: 20}), team("a", {1: 25, 2: 5}), team("x", {1: 0, 2: 25})]
    assert order(wins) == [(1, "a"), (2, "b"), (3, "x")]
    # Equal totals and wins (none): best single round decides.
    best = [team("p", {1: 15, 2: 15}), team("q", {1: 20, 2: 10}), team("top", {1: 30, 2: 30})]
    assert order(best) == [(1, "top"), (2, "q"), (3, "p")]
    # Everything equal but creation time: the earlier team ranks first.
    early = [
        team("late", {1: 10}, minutes=5),
        team("early", {1: 10}, minutes=1),
        team("w", {1: 50}),
    ]
    assert order(early) == [(1, "w"), (2, "early"), (3, "late")]


def test_round_ties_count_as_wins_for_all_tied_teams() -> None:
    got = {r.team_id: r.wins for r in rank([team("a", {1: 10, 2: 3}), team("b", {1: 10, 2: 5})])}
    assert got == {"a": 1, "b": 2}


def test_identical_everything_yields_equal_ranks() -> None:
    got = order([team("a", {1: 10}), team("b", {1: 10}), team("c", {1: 5})])
    assert got == [(1, "a"), (1, "b"), (3, "c")]


def test_empty() -> None:
    assert rank([]) == []
    assert trends([]) == {}


def test_trend_compares_rank_before_and_after_the_last_round() -> None:
    entries = [team("a", {1: 10, 2: 0}), team("b", {1: 5, 2: 20}), team("c", {1: 1, 2: 1})]
    assert trends(entries) == {"a": "down", "b": "up", "c": "same"}
    assert trends([team("solo", {1: 3})]) == {"solo": "same"}


scores = st.dictionaries(st.integers(1, 5), st.integers(-20, 60), max_size=5)


@given(st.lists(st.tuples(scores, st.integers(0, 3)), max_size=12), st.randoms())
def test_ranking_is_order_independent_and_monotonic(
    raw: list[tuple[dict[int, int], int]], rnd: random.Random
) -> None:
    entries = [team(f"t{i}", pr, m) for i, (pr, m) in enumerate(raw)]
    got = rank(entries)
    shuffled = list(entries)
    rnd.shuffle(shuffled)
    assert {(r.team_id, r.rank) for r in rank(shuffled)} == {(r.team_id, r.rank) for r in got}
    assert [r.rank for r in got] == sorted(r.rank for r in got)
    assert [r.total for r in got] == sorted((r.total for r in got), reverse=True)
    for i, r in enumerate(got):
        assert 1 <= r.rank <= i + 1
