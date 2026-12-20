"""Rating state, model parameters and the between-season prior (regulation-reset aware)."""

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from statistics import fmean
from typing import Any

# Seasons that start a new technical regulation cycle: car order does not carry across them.
# Data, never inferred; extend when a new cycle is announced.
REGULATION_RESETS: frozenset[int] = frozenset({2014, 2017, 2022, 2026})

# season -> {previous constructor ref: new ref}. Carries a team's history across a rename.
TEAM_LINEAGE: dict[int, dict[str, str]] = {
    2016: {"lotus_f1": "renault", "marussia": "manor"},
    2019: {"sauber": "alfa", "force_india": "racing_point"},
    2020: {"toro_rosso": "alphatauri"},
    2021: {"renault": "alpine", "racing_point": "aston_martin"},
    2024: {"alfa": "sauber", "alphatauri": "rb"},
    2026: {"sauber": "audi"},
}


@dataclass(frozen=True)
class Rating:
    mu: float
    sigma: float
    races: int


@dataclass(frozen=True)
class Ratings:
    drivers: dict[str, Rating]
    teams: dict[str, Rating]


@dataclass(frozen=True)
class RatingParams:
    k: float = 0.9  # update step per race (logistic scale: 1.0 mu ~ 73% head-to-head)
    team_share: float = 0.6  # share of each pairwise update credited to the team (car)
    sigma_new: float = 1.0  # uncertainty of an unseen driver or team
    sigma_floor: float = 0.25
    sigma_decay: float = 0.97  # per observed race
    sigma_offseason: float = 0.4  # added in quadrature between seasons, capped at sigma_new
    accident_weight: float = 0.5  # accident DNF: driver-only update at this fraction
    rookie_races: int = 3  # driver mu fully trusted from this many races, shrunk before
    team_regression_normal: float = 0.35
    team_regression_reset: float = 0.95
    driver_regression_normal: float = 0.35
    driver_regression_reset: float = 0.2
    reset_k_boost: float = 2.0
    reset_boost_rounds: int = 4
    quali_weight: float = 0.25  # qualifying update relative to a race (the grid counts too)
    quali_weight_reset: float = 1.0  # in the boosted rounds of a reset season


def ratings_to_json(r: Ratings) -> dict[str, dict[str, dict[str, float | int]]]:
    return {
        "drivers": {k: asdict(v) for k, v in r.drivers.items()},
        "teams": {k: asdict(v) for k, v in r.teams.items()},
    }


def ratings_from_json(data: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> Ratings:
    def load(group: str) -> dict[str, Rating]:
        return {
            k: Rating(float(v["mu"]), float(v["sigma"]), int(v["races"]))
            for k, v in data.get(group, {}).items()
        }

    return Ratings(drivers=load("drivers"), teams=load("teams"))


def new_season_prior(end: Ratings, params: RatingParams, season: int) -> Ratings:
    """Start-of-`season` ratings from the previous season's end: regress toward the mean,
    inflate sigma, apply team renames. In a reset season the car order is mostly discarded."""
    reset = season in REGULATION_RESETS
    teams = _regress(
        end.teams,
        params.team_regression_reset if reset else params.team_regression_normal,
        params,
        sigma=params.sigma_new if reset else None,
    )
    for old, new in TEAM_LINEAGE.get(season, {}).items():
        if old in teams and new not in teams:
            teams[new] = teams.pop(old)
    drivers = _regress(
        end.drivers,
        params.driver_regression_reset if reset else params.driver_regression_normal,
        params,
    )
    return Ratings(drivers=drivers, teams=teams)


def _regress(
    ratings: dict[str, Rating], amount: float, params: RatingParams, sigma: float | None = None
) -> dict[str, Rating]:
    if not ratings:
        return {}
    mean = fmean(r.mu for r in ratings.values())
    return {
        ref: replace(
            r,
            mu=mean + (r.mu - mean) * (1 - amount),
            sigma=sigma
            if sigma is not None
            else min(params.sigma_new, math.hypot(r.sigma, params.sigma_offseason)),
        )
        for ref, r in ratings.items()
    }
