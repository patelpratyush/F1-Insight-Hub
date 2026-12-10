import json

import pytest
from f1_core.ratings import (
    REGULATION_RESETS,
    Entry,
    RaceOutcome,
    Rating,
    RatingParams,
    Ratings,
    new_season_prior,
    qualifying_update,
    ratings_from_json,
    ratings_to_json,
    update_ratings,
)

PARAMS = RatingParams()

END_2025 = Ratings(
    drivers={"ver": Rating(1.0, 0.3, 200), "sai": Rating(-1.0, 0.3, 200)},
    teams={"red_bull": Rating(2.0, 0.3, 200), "sauber": Rating(-2.0, 0.3, 200)},
)


def test_ratings_json_round_trip() -> None:
    data = ratings_to_json(END_2025)
    assert data["drivers"]["ver"] == {"mu": 1.0, "sigma": 0.3, "races": 200}
    assert ratings_from_json(json.loads(json.dumps(data))) == END_2025


def test_regulation_resets_are_data() -> None:
    assert {2014, 2017, 2022, 2026} <= REGULATION_RESETS


def test_new_season_prior_regresses_toward_mean() -> None:
    p = new_season_prior(END_2025, PARAMS, 2025)
    assert p.teams["red_bull"].mu == pytest.approx(2.0 * (1 - PARAMS.team_regression_normal))
    assert p.drivers["ver"].mu == pytest.approx(1.0 * (1 - PARAMS.driver_regression_normal))
    assert p.drivers["ver"].races == 200


def test_sigma_increases_in_offseason_but_not_beyond_new() -> None:
    p = new_season_prior(END_2025, PARAMS, 2025)
    assert 0.3 < p.drivers["ver"].sigma <= PARAMS.sigma_new
    wide = Ratings(drivers={"x": Rating(0.0, PARAMS.sigma_new, 1)}, teams={})
    assert new_season_prior(wide, PARAMS, 2025).drivers["x"].sigma == PARAMS.sigma_new


def test_reset_season_teams_near_neutral_drivers_retained_lineage_inherited() -> None:
    p = new_season_prior(END_2025, PARAMS, 2026)
    assert abs(p.teams["red_bull"].mu) < 0.2
    assert p.teams["red_bull"].sigma == PARAMS.sigma_new
    assert p.drivers["ver"].mu == pytest.approx(0.8)
    # sauber became audi in 2026 and keeps its (regressed) history
    assert "sauber" not in p.teams
    assert p.teams["audi"].mu == pytest.approx(-2.0 * (1 - PARAMS.team_regression_reset))
    assert p.teams["audi"].races == 200


def test_new_team_without_lineage_starts_neutral() -> None:
    p = new_season_prior(END_2025, PARAMS, 2026)
    first = RaceOutcome(
        2026,
        1,
        [
            Entry("ver", "red_bull", 1, 1, None),
            Entry("bot", "cadillac", 2, 2, None),
        ],
    )
    after = update_ratings(p, first)
    assert "cadillac" not in p.teams
    assert after.teams["cadillac"].sigma < PARAMS.sigma_new  # started at sigma_new


def test_lineage_does_not_overwrite_an_existing_team() -> None:
    end = Ratings(drivers={}, teams={"sauber": Rating(-2.0, 0.3, 10), "audi": Rating(1.0, 0.3, 3)})
    p = new_season_prior(end, PARAMS, 2026)
    assert p.teams["audi"].races == 3


def test_empty_prior_stays_empty() -> None:
    assert new_season_prior(Ratings({}, {}), PARAMS, 2026) == Ratings({}, {})


def test_qualifying_counts_more_early_in_reset_season() -> None:
    def quali(season: int) -> RaceOutcome:
        return RaceOutcome(
            season, 1, [Entry("a", "ta", 1, None, None), Entry("b", "tb", 2, None, None)]
        )

    empty = Ratings({}, {})
    normal = qualifying_update(empty, quali(2025), PARAMS)
    reset = qualifying_update(empty, quali(2026), PARAMS)
    full_race = update_ratings(empty, quali(2025))
    assert 0 < normal.teams["ta"].mu < full_race.teams["ta"].mu
    assert reset.teams["ta"].mu > normal.teams["ta"].mu
