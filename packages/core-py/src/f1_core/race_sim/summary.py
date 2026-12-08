"""Per-driver probabilities from a simulation. DNFs count as lost for win/podium/points."""

from dataclasses import dataclass

import numpy as np

from f1_core.race_sim.model import SimulationResult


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
