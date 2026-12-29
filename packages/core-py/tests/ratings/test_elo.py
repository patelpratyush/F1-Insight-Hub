import pytest
from f1_core.ratings import (
    Entry,
    RaceOutcome,
    Rating,
    RatingParams,
    Ratings,
    update_ratings,
    win_strength,
)
from hypothesis import given
from hypothesis import strategies as st

EMPTY = Ratings(drivers={}, teams={})


def race(*refs: str, season: int = 2024, rnd: int = 5) -> RaceOutcome:
    """Drivers finish in argument order; driver `xN` drives for team `tN`."""
    return RaceOutcome(
        season=season,
        round=rnd,
        finishing=[
            Entry(driver_ref=r, team_ref=f"t{r}", position=i + 1, grid=i + 1, dnf_reason=None)
            for i, r in enumerate(refs)
        ],
    )


def test_winner_rating_increases_and_loser_decreases() -> None:
    after = update_ratings(EMPTY, race("a", "b", "c"))
    assert after.drivers["a"].mu > 0 > after.drivers["c"].mu
    assert after.teams["ta"].mu > 0 > after.teams["tc"].mu


def test_update_is_order_independent_within_one_race() -> None:
    outcome = race(*"abcdefghij")
    shuffled = outcome.finishing[5:] + outcome.finishing[:5][::-1]
    a = update_ratings(EMPTY, outcome)
    b = update_ratings(EMPTY, RaceOutcome(outcome.season, outcome.round, shuffled))
    assert a == b


def test_mechanical_dnf_does_not_penalise_driver() -> None:
    prior = update_ratings(EMPTY, race("a", "b", "c"))
    outcome = race("a", "b")
    outcome.finishing.append(
        Entry(driver_ref="c", team_ref="tc", position=None, grid=3, dnf_reason="mechanical")
    )
    after = update_ratings(prior, outcome)
    assert after.drivers["c"] == prior.drivers["c"]
    assert after.teams["tc"].mu < prior.teams["tc"].mu


def test_accident_dnf_penalises_driver_weakly_and_not_team() -> None:
    prior = update_ratings(EMPTY, race("a", "b", "c"))
    crash = race("a", "b")
    crash.finishing.append(
        Entry(driver_ref="c", team_ref="tc", position=None, grid=3, dnf_reason="accident")
    )
    after = update_ratings(prior, crash)
    assert after.teams["tc"].mu == prior.teams["tc"].mu
    driver_loss = prior.drivers["c"].mu - after.drivers["c"].mu
    last_place = update_ratings(prior, race("a", "b", "c"))
    assert 0 < driver_loss < prior.drivers["c"].mu - last_place.drivers["c"].mu


def test_other_dnf_is_ignored() -> None:
    outcome = race("a", "b")
    outcome.finishing.append(
        Entry(driver_ref="c", team_ref="tc", position=None, grid=3, dnf_reason="other")
    )
    after = update_ratings(EMPTY, outcome)
    assert after.drivers["c"] == Rating(0.0, RatingParams().sigma_new, 0)


def test_rookie_rating_shrinks_toward_team_mean() -> None:
    ratings = Ratings(
        drivers={"rookie": Rating(3.0, 1.0, 1), "veteran": Rating(3.0, 0.3, 50)},
        teams={"t": Rating(0.5, 0.3, 50)},
    )
    rookie_mu, rookie_sigma = win_strength(ratings, "rookie", "t")
    veteran_mu, _ = win_strength(ratings, "veteran", "t")
    assert 0.5 < rookie_mu < veteran_mu == pytest.approx(3.5)
    assert rookie_sigma > 1.0
    unknown_mu, unknown_sigma = win_strength(ratings, "nobody", "t")
    assert unknown_mu == 0.5 and unknown_sigma > 1.0
    assert win_strength(ratings, "nobody", "new_team") == pytest.approx((0.0, 2**0.5))


def test_sigma_decreases_with_more_races_and_is_floored() -> None:
    params = RatingParams()
    r = EMPTY
    sigmas = []
    for rnd in range(1, 80):
        r = update_ratings(r, race("a", "b", rnd=rnd), params)
        sigmas.append(r.drivers["a"].sigma)
    assert sigmas[0] < params.sigma_new
    assert sigmas[10] < sigmas[0]
    assert sigmas[-1] == params.sigma_floor
    assert r.drivers["a"].races == 79


def test_empty_or_single_entry_race_is_a_noop() -> None:
    prior = update_ratings(EMPTY, race("a", "b"))
    assert update_ratings(prior, RaceOutcome(2024, 6, [])) is prior
    assert update_ratings(prior, race("a", rnd=6)) is prior


def test_reset_season_early_rounds_learn_faster() -> None:
    normal = update_ratings(EMPTY, race("a", "b", season=2025, rnd=1))
    reset_early = update_ratings(EMPTY, race("a", "b", season=2026, rnd=1))
    reset_late = update_ratings(EMPTY, race("a", "b", season=2026, rnd=5))
    assert reset_early.teams["ta"].mu == pytest.approx(2 * normal.teams["ta"].mu)
    assert reset_late.teams["ta"].mu == pytest.approx(normal.teams["ta"].mu)


def test_weight_scales_the_update() -> None:
    full = update_ratings(EMPTY, race("a", "b"))
    half = update_ratings(EMPTY, race("a", "b"), weight=0.5)
    assert half.drivers["a"].mu == pytest.approx(full.drivers["a"].mu / 2)


@given(st.permutations(range(20)))
def test_ratings_mean_is_conserved_across_update(order: list[int]) -> None:
    prior = update_ratings(EMPTY, race(*(f"d{i}" for i in range(20))))
    after = update_ratings(prior, race(*(f"d{i}" for i in order), rnd=6))
    before_sum = sum(r.mu for r in prior.drivers.values()) + sum(r.mu for r in prior.teams.values())
    after_sum = sum(r.mu for r in after.drivers.values()) + sum(r.mu for r in after.teams.values())
    assert after_sum == pytest.approx(before_sum, abs=1e-9)


def test_new_team_starts_at_the_field_average_not_zero() -> None:
    """Team ratings drift over years (Cadillac 2026 joined a field averaging -5.3)."""
    prior = Ratings(
        drivers={},
        teams={"ta": Rating(-5.0, 0.3, 50), "tb": Rating(-5.0, 0.3, 50)},
    )
    after = update_ratings(prior, race("a", "b", "c"))
    assert after.teams["tc"].mu < -5.0  # started at -5 and finished last
    assert after.teams["tc"].sigma == pytest.approx(RatingParams().sigma_new * 0.97)
