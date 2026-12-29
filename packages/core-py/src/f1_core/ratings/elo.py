"""Team-plus-driver Bradley-Terry/Elo update over all pairwise finishing orders."""

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from f1_core.ratings.priors import REGULATION_RESETS, Rating, RatingParams, Ratings

DnfReason = Literal["mechanical", "accident", "other"]


@dataclass(frozen=True)
class Entry:
    driver_ref: str
    team_ref: str
    position: int | None  # None: not classified (see dnf_reason)
    grid: int | None
    dnf_reason: DnfReason | None


@dataclass(frozen=True)
class RaceOutcome:
    season: int
    round: int
    finishing: list[Entry]


def seed_new_teams(
    r: Ratings,
    team_refs: Iterable[str],
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
) -> Ratings:
    """Adds teams never seen before at the average of the rated teams among `team_refs`.
    Team ratings drift over the years (mechanical DNFs remove rating from the pool), so a
    fixed 0 would put a new team far above or below the field."""
    refs = set(team_refs)
    known = [r.teams[t].mu for t in refs if t in r.teams]
    new = refs - set(r.teams)
    if not new:
        return r
    mean = sum(known) / len(known) if known else 0.0
    return Ratings(
        drivers=r.drivers,
        teams={**r.teams, **{t: Rating(mean, params.sigma_new, 0) for t in sorted(new)}},
    )


def update_ratings(
    prior: Ratings,
    outcome: RaceOutcome,
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
    *,
    weight: float = 1.0,
) -> Ratings:
    """A driver's strength is team.mu + driver.mu. Every classified pair moves both, split by
    `team_share`. Mechanical DNFs count as losses for the team only; accident DNFs for the driver
    only, at `accident_weight`. `weight` scales the step (qualifying uses < 1)."""
    classified = sorted(
        (e for e in outcome.finishing if e.position is not None),
        key=lambda e: (e.position, e.driver_ref),
    )
    if len(classified) < 2:
        return prior
    drivers = dict(prior.drivers)
    teams = dict(seed_new_teams(prior, (e.team_ref for e in outcome.finishing), params).teams)
    for e in outcome.finishing:
        drivers.setdefault(e.driver_ref, Rating(0.0, params.sigma_new, 0))

    k = params.k * weight
    if outcome.season in REGULATION_RESETS and outcome.round <= params.reset_boost_rounds:
        k *= params.reset_k_boost
    share = params.team_share

    def gain(a: Entry, b: Entry) -> float:
        """Step for `a` beating `b`: large when the win was unexpected."""
        sa = teams[a.team_ref].mu + drivers[a.driver_ref].mu
        sb = teams[b.team_ref].mu + drivers[b.driver_ref].mu
        return k * (1.0 - 1.0 / (1.0 + math.exp(-(sa - sb))))

    d_delta: defaultdict[str, float] = defaultdict(float)
    t_delta: defaultdict[str, float] = defaultdict(float)
    for i, a in enumerate(classified):
        for b in classified[i + 1 :]:
            g = gain(a, b)
            t_delta[a.team_ref] += g * share
            t_delta[b.team_ref] -= g * share
            d_delta[a.driver_ref] += g * (1 - share)
            d_delta[b.driver_ref] -= g * (1 - share)

    dnfs = sorted(
        (e for e in outcome.finishing if e.position is None and e.dnf_reason is not None),
        key=lambda e: e.driver_ref,
    )
    for loser in dnfs:
        for winner in classified:
            g = gain(winner, loser)
            if loser.dnf_reason == "mechanical":
                t_delta[loser.team_ref] -= g * share
            elif loser.dnf_reason == "accident":
                d_delta[loser.driver_ref] -= g * (1 - share) * params.accident_weight

    n = len(classified) + len(dnfs) - 1  # opponents per entry
    for ref, d in d_delta.items():
        drivers[ref] = _observe(drivers[ref], d / n, params)
    for ref, d in t_delta.items():
        teams[ref] = _observe(teams[ref], d / n, params)
    return Ratings(drivers=drivers, teams=teams)


def _observe(r: Rating, delta: float, params: RatingParams) -> Rating:
    return Rating(r.mu + delta, max(params.sigma_floor, r.sigma * params.sigma_decay), r.races + 1)


def win_strength(
    r: Ratings,
    driver_ref: str,
    team_ref: str,
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
) -> tuple[float, float]:
    """Combined (mu, sigma). A driver with few races is shrunk toward the team mean."""
    unseen = Rating(0.0, params.sigma_new, 0)
    team = r.teams.get(team_ref, unseen)
    driver = r.drivers.get(driver_ref, unseen)
    trust = min(1.0, driver.races / params.rookie_races)
    return team.mu + trust * driver.mu, math.hypot(team.sigma, driver.sigma)
