"""Vectorised Monte Carlo race simulation: no Python loops over simulations."""

import numpy as np
import numpy.typing as npt

from f1_core.race_sim.model import (
    BASE_DNF,
    GRID_POWER,
    GRID_WEIGHT,
    GRID_WEIGHT_PREDICTED,
    RAIN_DNF_BUMP,
    SC_GAP_KEEP,
    SIGMA_RACE,
    SIGMA_RAIN,
    RaceContext,
    SimulationResult,
)
from f1_core.ratings import seed_new_teams, win_strength


def grid_bonus(ctx: RaceContext, d: int) -> npt.NDArray[np.float64]:
    """Pace advantage per grid slot (index 0 = pole) for a field of `d` cars."""
    weight = GRID_WEIGHT_PREDICTED if ctx.grid_source == "predicted" else GRID_WEIGHT
    share: npt.NDArray[np.float64] = ((d - np.arange(d)) / d) ** GRID_POWER
    return ctx.track.overtaking_difficulty * weight * share


def simulate_race(ctx: RaceContext, n: int = 10_000, seed: int = 0) -> SimulationResult:
    if not ctx.grid:
        raise ValueError("grid is empty")
    rng = np.random.Generator(np.random.PCG64(seed))
    drivers = sorted(ctx.grid, key=lambda r: (ctx.grid[r], r))
    d = len(drivers)
    ratings = seed_new_teams(ctx.ratings, ctx.teams.values())
    strength = np.array([win_strength(ratings, r, ctx.teams[r]) for r in drivers])
    mu, sig = strength[:, 0], strength[:, 1]
    bonus = grid_bonus(ctx, d)
    sigma_total = np.sqrt(sig**2 + SIGMA_RACE**2 + (ctx.rain_probability * SIGMA_RAIN) ** 2)
    pace = mu + bonus + rng.standard_normal((n, d)) * sigma_total

    sc = rng.random(n) < ctx.safety_car_rate
    mean = pace.mean(axis=1, keepdims=True)
    pace = np.where(sc[:, None], mean + SC_GAP_KEEP * (pace - mean), pace)

    p_dnf = np.clip(BASE_DNF + ctx.rain_probability * RAIN_DNF_BUMP, 0, 0.5)
    dnf = rng.random((n, d)) < p_dnf
    # A race always has a winner: if every car retires, the fastest one is classified.
    wiped = np.flatnonzero(dnf.all(axis=1))
    dnf[wiped, pace[wiped].argmax(axis=1)] = False

    key = np.where(dnf, -np.inf, pace)
    order = np.argsort(-key, axis=1, kind="stable")
    finish = np.empty_like(order)
    finish[np.arange(n)[:, None], order] = np.arange(1, d + 1)[None, :]
    return SimulationResult(finish_matrix=finish, dnf_matrix=dnf, driver_order=drivers)
