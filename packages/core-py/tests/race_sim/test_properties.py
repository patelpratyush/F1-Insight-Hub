from dataclasses import replace

import pytest
from f1_core.race_sim import NEUTRAL_TRACK, RaceContext, simulate_race, summarize
from f1_core.ratings import (
    Entry,
    RaceOutcome,
    Rating,
    RatingParams,
    Ratings,
    new_season_prior,
    update_ratings,
)
from hypothesis import given, settings
from hypothesis import strategies as st


def field(size: int, rain: float = 0.0) -> RaceContext:
    refs = [f"d{i:02d}" for i in range(size)]
    return RaceContext(
        grid={r: i + 1 for i, r in enumerate(refs)},
        teams={r: f"t{i // 2}" for i, r in enumerate(refs)},
        ratings=Ratings(
            drivers={r: Rating(0.1 * (size - i) / size, 0.4, 20) for i, r in enumerate(refs)},
            teams={f"t{i}": Rating(0.2 - 0.04 * i, 0.4, 20) for i in range(size)},
        ),
        rain_probability=rain,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.3,
    )


@settings(max_examples=40, deadline=None)
@given(st.floats(0, 1), st.integers(5, 22))
def test_probabilities_valid_for_any_rain_and_field_size(rain: float, size: int) -> None:
    preds = summarize(simulate_race(field(size, rain), n=500, seed=7))
    assert sum(p.win_prob for p in preds) == pytest.approx(1.0)
    for p in preds:
        for prob in (p.win_prob, p.podium_prob, p.points_prob, p.dnf_prob):
            assert 0.0 <= prob <= 1.0
        assert p.win_prob <= p.podium_prob <= p.points_prob
        assert 1 <= p.position_ci95[0] <= p.expected_position <= p.position_ci95[1] <= size


def test_sensitivity_small_rating_change_small_probability_change() -> None:
    base = field(20)
    bumped_driver = replace(base.ratings.drivers["d05"], mu=base.ratings.drivers["d05"].mu + 0.02)
    bumped = replace(
        base, ratings=Ratings({**base.ratings.drivers, "d05": bumped_driver}, base.ratings.teams)
    )
    a = summarize(simulate_race(base, n=5000, seed=11))
    b = summarize(simulate_race(bumped, n=5000, seed=11))
    for pa, pb in zip(a, b, strict=True):
        assert abs(pa.win_prob - pb.win_prob) < 0.01
        assert abs(pa.expected_position - pb.expected_position) < 0.2
    d05 = next(p for p in b if p.driver_ref == "d05").win_prob
    assert d05 >= next(p for p in a if p.driver_ref == "d05").win_prob


def test_reset_season_intervals_tighten_as_rounds_accumulate() -> None:
    """Amendment 5: interval width after round 1 of a reset season > after round 10."""
    params = RatingParams()
    teams = [f"t{i}" for i in range(10)]
    drivers = [f"d{i:02d}" for i in range(20)]
    team_of = {d: teams[i // 2] for i, d in enumerate(drivers)}
    end_2025 = Ratings(
        drivers={d: Rating(0.0, 0.3, 100) for d in drivers},
        teams={t: Rating(1.0 - 0.2 * i, 0.3, 100) for i, t in enumerate(teams)},
    )
    ratings = new_season_prior(end_2025, params, 2026)
    # the new car order is the reverse of the old one
    true_order = drivers[::-1]

    def width_after(rounds: int) -> float:
        r = ratings
        for rnd in range(1, rounds + 1):
            r = update_ratings(
                r,
                RaceOutcome(
                    2026,
                    rnd,
                    [Entry(d, team_of[d], i + 1, i + 1, None) for i, d in enumerate(true_order)],
                ),
                params,
            )
        ctx = RaceContext(
            grid={d: i + 1 for i, d in enumerate(true_order)},
            teams=team_of,
            ratings=r,
            rain_probability=0.0,
            track=NEUTRAL_TRACK,
            safety_car_rate=0.0,
        )
        preds = summarize(simulate_race(ctx, n=4000, seed=5))
        return sum(p.position_ci95[1] - p.position_ci95[0] for p in preds) / len(preds)

    assert width_after(1) > width_after(10)
