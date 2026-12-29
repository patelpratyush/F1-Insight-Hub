from dataclasses import replace

import numpy as np
import pytest
from f1_core.race_sim import (
    NEUTRAL_TRACK,
    RaceContext,
    SimulationResult,
    TrackProfile,
    simulate_race,
    summarize,
)
from f1_core.race_sim.simulate import grid_bonus
from f1_core.ratings import Rating, Ratings


def ctx(
    size: int = 20,
    *,
    mus: dict[str, float] | None = None,
    rain: float = 0.0,
    track: TrackProfile = NEUTRAL_TRACK,
    sc: float = 0.0,
) -> RaceContext:
    refs = [f"d{i:02d}" for i in range(size)]
    mus = mus or {}
    return RaceContext(
        grid={r: i + 1 for i, r in enumerate(refs)},
        teams={r: f"t{r}" for r in refs},
        ratings=Ratings(
            drivers={r: Rating(mus.get(r, 0.0), 0.3, 50) for r in refs},
            teams={f"t{r}": Rating(0.0, 0.3, 50) for r in refs},
        ),
        rain_probability=rain,
        track=track,
        safety_car_rate=sc,
    )


def by_ref(c: RaceContext, n: int = 4000, seed: int = 0) -> dict[str, float]:
    return {p.driver_ref: p.win_prob for p in summarize(simulate_race(c, n=n, seed=seed))}


def test_win_probabilities_sum_to_one() -> None:
    preds = summarize(simulate_race(ctx(rain=0.7, sc=0.5), n=5000, seed=3))
    assert sum(p.win_prob for p in preds) == pytest.approx(1.0, abs=1e-12)


def test_podium_probabilities_sum_to_three_over_finishers() -> None:
    result = simulate_race(ctx(), n=5000, seed=1)
    preds = summarize(result)
    finishers = (~result.dnf_matrix).sum(axis=1)
    expected = np.minimum(3, finishers).mean()
    assert sum(p.podium_prob for p in preds) == pytest.approx(expected, abs=1e-9)
    assert sum(p.points_prob for p in preds) == pytest.approx(
        np.minimum(10, finishers).mean(), abs=1e-9
    )


def test_same_seed_is_byte_identical() -> None:
    a = simulate_race(ctx(rain=0.3, sc=0.4), n=2000, seed=42)
    b = simulate_race(ctx(rain=0.3, sc=0.4), n=2000, seed=42)
    assert np.array_equal(a.finish_matrix, b.finish_matrix)
    assert np.array_equal(a.dnf_matrix, b.dnf_matrix)
    assert summarize(a) == summarize(b)


def test_different_seed_differs_but_summaries_close() -> None:
    a = simulate_race(ctx(), n=10_000, seed=1)
    b = simulate_race(ctx(), n=10_000, seed=2)
    assert not np.array_equal(a.finish_matrix, b.finish_matrix)
    for pa, pb in zip(summarize(a), summarize(b), strict=True):
        assert abs(pa.win_prob - pb.win_prob) < 0.03
        assert abs(pa.expected_position - pb.expected_position) < 0.3


def test_stronger_rating_wins_more_often() -> None:
    front_row = by_ref(ctx(mus={"d01": 1.5}))
    assert front_row["d01"] == max(front_row.values())  # beats an average driver on pole
    # From 11th the grid keeps the pole-sitter favourite, but the rating still counts.
    assert by_ref(ctx(mus={"d10": 1.5}))["d10"] > 3 * by_ref(ctx())["d10"]


def test_pole_sitter_advantage_larger_on_hard_to_overtake_track() -> None:
    monaco = TrackProfile(overtaking_difficulty=1.0, power_sensitivity=0.3, deg_severity=0.2)
    monza = TrackProfile(overtaking_difficulty=0.1, power_sensitivity=1.0, deg_severity=0.4)
    assert by_ref(ctx(track=monaco))["d00"] > 1.3 * by_ref(ctx(track=monza))["d00"]


def test_rain_widens_distribution_and_still_sums_to_one() -> None:
    # the favourite: the strongest driver, on pole
    dry_result = simulate_race(ctx(mus={"d00": 1.0}), n=5000, seed=0)
    wet_result = simulate_race(ctx(mus={"d00": 1.0}, rain=1.0), n=5000, seed=0)
    dry, wet = summarize(dry_result), summarize(wet_result)
    assert wet[0].win_prob < dry[0].win_prob
    assert wet[0].dnf_prob > dry[0].dnf_prob

    # spread of the favourite's finishing position among the cars that finished
    def spread(result: SimulationResult) -> float:
        return float(result.finish_matrix[~result.dnf_matrix[:, 0], 0].std())

    assert spread(wet_result) > spread(dry_result)
    assert sum(p.win_prob for p in wet) == pytest.approx(1.0)


def test_reduced_field_of_14_works() -> None:
    result = simulate_race(ctx(14), n=2000, seed=0)
    preds = summarize(result)
    assert result.finish_matrix.shape == (2000, 14)
    assert len(preds) == 14
    assert sum(p.win_prob for p in preds) == pytest.approx(1.0)
    assert all(1 <= p.position_ci95[0] <= p.position_ci95[1] <= 14 for p in preds)


def test_single_driver_grid_wins_with_probability_one_or_dnf() -> None:
    (only,) = summarize(simulate_race(ctx(1, rain=1.0), n=1000, seed=0))
    assert only.win_prob + only.dnf_prob == pytest.approx(1.0)
    assert only.win_prob == 1.0  # a race always has a winner: the last car running


def test_unknown_driver_and_team_use_neutral_rating() -> None:
    c = ctx(3)
    c = RaceContext(
        grid={**c.grid, "rookie": 4},
        teams={**c.teams, "rookie": "new_team"},
        ratings=c.ratings,
        rain_probability=0.0,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.0,
    )
    preds = summarize(simulate_race(c, n=1000, seed=0))
    assert [p.driver_ref for p in preds] == ["d00", "d01", "d02", "rookie"]


def test_empty_grid_is_rejected() -> None:
    with pytest.raises(ValueError, match="grid"):
        simulate_race(ctx(0))


def test_zero_and_hundred_percent_probabilities_are_finite() -> None:
    preds = summarize(simulate_race(ctx(mus={"d00": 50.0}), n=500, seed=0))
    leader = preds[0]
    assert leader.win_prob + leader.dnf_prob == pytest.approx(1.0)
    assert min(p.win_prob for p in preds) == 0.0
    assert all(np.isfinite(p.expected_position) for p in preds)


def test_new_team_is_rated_like_the_field_not_above_it() -> None:
    c = ctx()
    teams = {t: Rating(-5.0, 0.3, 50) for t in c.ratings.teams}
    del teams["td19"]  # a brand-new team, starting last
    new = by_ref(replace(c, ratings=Ratings(drivers=c.ratings.drivers, teams=teams)))
    known = by_ref(
        replace(
            c,
            ratings=Ratings(
                drivers=c.ratings.drivers, teams={**teams, "td19": Rating(-5.0, 1.0, 0)}
            ),
        )
    )
    assert new["d19"] == known["d19"]  # same chance as an average car from that slot
    assert new["d19"] < 0.05  # before the fix: 43%, favourite from last


def test_grid_advantage_is_worth_more_per_place_at_the_front() -> None:
    bonus = grid_bonus(ctx(), 20)
    assert list(bonus) == sorted(bonus, reverse=True)
    assert bonus[0] - bonus[1] > 1.5 * (bonus[10] - bonus[11])


def test_an_estimated_grid_counts_less_than_the_official_one() -> None:
    official = by_ref(ctx())["d00"]
    estimated = by_ref(replace(ctx(), grid_source="predicted"))["d00"]
    assert estimated < 0.75 * official
