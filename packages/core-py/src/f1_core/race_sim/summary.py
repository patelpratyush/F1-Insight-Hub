"""Per-driver probabilities from a simulation. DNFs count as lost for win/podium/points."""

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from f1_core.race_sim.model import (
    MODEL_VERSION,
    GridSource,
    RaceContext,
    SimulationResult,
    TrackProfile,
)
from f1_core.race_sim.simulate import simulate_race
from f1_core.ratings import Ratings, ratings_from_json, ratings_to_json


@dataclass(frozen=True)
class DriverPrediction:
    driver_ref: str
    win_prob: float
    podium_prob: float
    points_prob: float
    expected_position: float
    position_ci95: tuple[int, int]
    dnf_prob: float


def summarize(result: SimulationResult) -> list[DriverPrediction]:
    finish, running = result.finish_matrix, ~result.dnf_matrix
    lo = np.percentile(finish, 2.5, axis=0, method="lower")
    hi = np.percentile(finish, 97.5, axis=0, method="higher")
    win = ((finish == 1) & running).mean(axis=0)
    podium = ((finish <= 3) & running).mean(axis=0)
    points = ((finish <= 10) & running).mean(axis=0)
    expected = finish.mean(axis=0)
    dnf = result.dnf_matrix.mean(axis=0)
    return [
        DriverPrediction(
            driver_ref=ref,
            win_prob=float(win[i]),
            podium_prob=float(podium[i]),
            points_prob=float(points[i]),
            expected_position=float(expected[i]),
            position_ci95=(int(lo[i]), int(hi[i])),
            dnf_prob=float(dnf[i]),
        )
        for i, ref in enumerate(result.driver_order)
    ]


def run_inputs(ctx: RaceContext, n: int, seed: int, grid_source: GridSource) -> dict[str, Any]:
    """JSON-ready record of everything `replay_run` needs (ratings cut down to the field)."""
    teams = set(ctx.teams.values())
    field = Ratings(
        drivers={k: v for k, v in ctx.ratings.drivers.items() if k in ctx.grid},
        teams={k: v for k, v in ctx.ratings.teams.items() if k in teams},
    )
    return {
        "model_version": MODEL_VERSION,
        "seed": seed,
        "n": n,
        "grid_source": grid_source,
        "grid": dict(ctx.grid),
        "teams": dict(ctx.teams),
        "ratings": ratings_to_json(field),
        "rain_probability": ctx.rain_probability,
        "track": asdict(ctx.track),
        "safety_car_rate": ctx.safety_car_rate,
    }


def replay_run(inputs: dict[str, Any]) -> dict[str, Any]:
    """Pure: the stored output of a run is exactly replay_run(its inputs) for the same model."""
    ctx = RaceContext(
        grid={k: int(v) for k, v in inputs["grid"].items()},
        teams=dict(inputs["teams"]),
        ratings=ratings_from_json(inputs["ratings"]),
        rain_probability=float(inputs["rain_probability"]),
        track=TrackProfile(**inputs["track"]),
        safety_car_rate=float(inputs["safety_car_rate"]),
        grid_source=inputs["grid_source"],
    )
    preds = summarize(simulate_race(ctx, n=int(inputs["n"]), seed=int(inputs["seed"])))
    return {"drivers": [{**asdict(p), "position_ci95": list(p.position_ci95)} for p in preds]}
