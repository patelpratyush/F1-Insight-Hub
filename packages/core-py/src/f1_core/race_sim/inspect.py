"""Looks inside a prediction run: how its simulation built up, and what each input contributed.

Everything here re-runs the published model on a run's stored inputs. Nothing is fitted or estimated
separately, so none of it can disagree with the prediction it describes."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import numpy.typing as npt

from f1_core.race_sim.model import MODEL_VERSION, RaceContext, SimulationResult, TrackProfile
from f1_core.race_sim.simulate import grid_bonus, simulate_race
from f1_core.race_sim.summary import summarize
from f1_core.ratings import Rating, Ratings, ratings_from_json, seed_new_teams, win_strength

CHECKPOINTS = (10, 25, 50, 100, 250, 500, 1_000, 2_500, 5_000, 10_000)
SAMPLES = 60
# Simulations per counterfactual. As many as a published run, so the starting point is its numbers.
EXPLAIN_SIMS = 10_000


class ModelVersionError(ValueError):
    """The run was made by a model this code no longer contains."""


def context_of(inputs: Mapping[str, Any]) -> RaceContext:
    if inputs["model_version"] != MODEL_VERSION:
        raise ModelVersionError(inputs["model_version"])
    return RaceContext(
        grid={k: int(v) for k, v in inputs["grid"].items()},
        teams=dict(inputs["teams"]),
        ratings=ratings_from_json(inputs["ratings"]),
        rain_probability=float(inputs["rain_probability"]),
        track=TrackProfile(**inputs["track"]),
        safety_car_rate=float(inputs["safety_car_rate"]),
        grid_source=inputs["grid_source"],
    )


@dataclass(frozen=True)
class Checkpoint:
    n: int
    # Per driver, then per position: how many of the first n races ended there, cars still running.
    finishes: list[list[int]]
    retirements: list[int]


@dataclass(frozen=True)
class SampleRace:
    order: list[int]  # driver indices, winner first, retirements last
    retired: list[int]


@dataclass(frozen=True)
class SimulationView:
    n: int
    drivers: list[str]  # grid order
    checkpoints: list[Checkpoint]
    samples: list[SampleRace]  # the first races of the run, exactly as simulated


def view_simulation(result: SimulationResult, samples: int = SAMPLES) -> SimulationView:
    n, d = result.finish_matrix.shape
    index = result.finish_matrix - 1 + np.arange(d) * d
    running = ~result.dnf_matrix
    stops = [c for c in CHECKPOINTS if c < n] + [n]
    checkpoints = []
    for stop in stops:
        counts = np.bincount(index[:stop][running[:stop]], minlength=d * d).reshape(d, d)
        out = result.dnf_matrix[:stop].sum(axis=0)
        checkpoints.append(Checkpoint(stop, counts.tolist(), out.tolist()))
    return SimulationView(
        n=n,
        drivers=result.driver_order,
        checkpoints=checkpoints,
        samples=[
            SampleRace(
                order=np.argsort(result.finish_matrix[i]).tolist(),
                retired=np.flatnonzero(result.dnf_matrix[i]).tolist(),
            )
            for i in range(min(samples, n))
        ],
    )


def scenario_run(
    inputs: Mapping[str, Any], *, n: int, seed: int, rain_probability: float, safety_car_rate: float
) -> SimulationResult:
    """The published model on this run's field, with the reader's own assumptions."""
    ctx = replace(
        context_of(inputs), rain_probability=rain_probability, safety_car_rate=safety_car_rate
    )
    return simulate_race(ctx, n=n, seed=seed)


def view_run(inputs: Mapping[str, Any]) -> SimulationResult:
    """The stored run, simulated again from its own seed: the same races, not similar ones."""
    return simulate_race(context_of(inputs), n=int(inputs["n"]), seed=int(inputs["seed"]))


def matches(result: SimulationResult, stored: Sequence[Mapping[str, Any]]) -> bool:
    """Whether a re-run reproduced the published probabilities."""
    again = {p.driver_ref: p for p in summarize(result)}
    return len(again) == len(stored) and all(
        (p := again.get(row["driver_ref"])) is not None
        and abs(p.win_prob - row["win_prob"]) < 1e-9
        and abs(p.expected_position - row["expected_position"]) < 1e-9
        for row in stored
    )


@dataclass(frozen=True)
class WhatIf:
    win_prob: float
    expected_position: float


@dataclass(frozen=True)
class DriverExplanation:
    driver_ref: str
    # Parts of the car's average simulated pace, in rating units relative to the field's average.
    # They add up to pace exactly, because that is how the model builds it.
    team: float
    driver: float
    grid: float
    pace: float
    spread: float  # one standard deviation of this driver's pace from race to race
    base: WhatIf
    # The same races with one input swapped for the field's average.
    average_team: WhatIf
    average_driver: WhatIf
    no_grid: WhatIf  # nobody gains anything from their grid slot
    races_seen: int  # by this driver's rating


def _what_if(result: SimulationResult, column: int) -> WhatIf:
    finish, running = result.finish_matrix[:, column], ~result.dnf_matrix[:, column]
    return WhatIf(float(((finish == 1) & running).mean()), float(finish.mean()))


def _mean(values: npt.NDArray[np.float64]) -> float:
    return float(values.mean())


def explain_run(inputs: Mapping[str, Any], n: int = EXPLAIN_SIMS) -> list[DriverExplanation]:
    ctx = context_of(inputs)
    seed = int(inputs["seed"])
    n = min(n, int(inputs["n"]))
    ratings = seed_new_teams(ctx.ratings, ctx.teams.values())
    ctx = replace(ctx, ratings=ratings)
    base = simulate_race(ctx, n, seed)
    drivers = base.driver_order
    total, spread = np.array([win_strength(ratings, r, ctx.teams[r]) for r in drivers]).T
    team = np.array([ratings.teams[ctx.teams[r]].mu for r in drivers])
    own = total - team  # what is left of a driver's rating after the model's rookie discount
    bonus = grid_bonus(ctx, len(drivers))
    pace = total + bonus
    level = simulate_race(
        replace(ctx, track=replace(ctx.track, overtaking_difficulty=0.0)), n, seed
    )

    def swapped(column: int, team_mu: float, own_mu: float) -> WhatIf:
        """The same seed with one driver's strength replaced, uncertainty unchanged."""
        ref = drivers[column]
        alias = f"{ref}#"  # a car of its own, so a team-mate keeps theirs
        car = ratings.teams[ctx.teams[ref]]
        driver = ratings.drivers.get(ref)
        races = 10**6  # past any rookie discount: own_mu is already discounted
        sigma = driver.sigma if driver else float(np.sqrt(spread[column] ** 2 - car.sigma**2))
        changed = Ratings(
            drivers={**ratings.drivers, ref: Rating(own_mu, sigma, races)},
            teams={**ratings.teams, alias: Rating(team_mu, car.sigma, car.races)},
        )
        run = simulate_race(replace(ctx, teams={**ctx.teams, ref: alias}, ratings=changed), n, seed)
        return _what_if(run, column)

    return [
        DriverExplanation(
            driver_ref=ref,
            team=float(team[i]) - _mean(team),
            driver=float(own[i]) - _mean(own),
            grid=float(bonus[i]) - _mean(bonus),
            pace=float(pace[i]) - _mean(pace),
            spread=float(spread[i]),
            base=_what_if(base, i),
            average_team=swapped(i, _mean(team), float(own[i])),
            average_driver=swapped(i, float(team[i]), _mean(own)),
            no_grid=_what_if(level, i),
            races_seen=ratings.drivers[ref].races if ref in ratings.drivers else 0,
        )
        for i, ref in enumerate(drivers)
    ]
