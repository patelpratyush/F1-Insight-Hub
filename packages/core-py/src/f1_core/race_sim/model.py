"""Race simulation inputs, outputs and model constants (rating units: logistic, 1.0 ~ 73%
head-to-head)."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

from f1_core.ratings import Ratings

# Version of the whole prediction model (ratings + simulation). Bump on any change to
# f1_core.ratings or f1_core.race_sim that can change an output; stored on every run/snapshot.
MODEL_VERSION = "1.2.0"

# Grid advantage of pole over last on a track where overtaking is impossible (difficulty 1.0).
# Tuned with SIGMA_RACE on 2014-2023 (2024-2026 held out). The advantage of slot i (0 = pole)
# is GRID_WEIGHT * ((d - i) / d) ** GRID_POWER: worth more per place at the front.
GRID_WEIGHT = 8.0
GRID_POWER = 2.0
# Before qualifying the grid is only estimated from ratings, so it counts for less.
GRID_WEIGHT_PREDICTED = 4.0
# Race-day pace noise every driver has on top of rating uncertainty (setup, starts, strategy).
SIGMA_RACE = 1.0
# Extra pace noise at rain probability 1.0 (scaled linearly by the probability).
SIGMA_RAIN = 0.8
# Per-car DNF probability in a dry race (about 17% in 2014-2021, 13% in 2022-2026), and the
# bump at rain 1.0.
BASE_DNF = 0.14
RAIN_DNF_BUMP = 0.08
# A safety car keeps this fraction of the pace gaps (compresses the field by 40%).
SC_GAP_KEEP = 0.6
# Share of races with at least one safety car when no track-specific rate is known.
DEFAULT_SAFETY_CAR_RATE = 0.5


@dataclass(frozen=True)
class TrackProfile:
    overtaking_difficulty: float  # 0 easy (Monza) .. 1 impossible (Monaco)
    power_sensitivity: float  # 0..1
    deg_severity: float  # 0 gentle .. 1 brutal tyre wear


NEUTRAL_TRACK = TrackProfile(overtaking_difficulty=0.5, power_sensitivity=0.5, deg_severity=0.5)


GridSource = Literal["official", "predicted"]


@dataclass(frozen=True)
class RaceContext:
    grid: dict[str, int]  # driver_ref -> grid slot (1 = pole)
    teams: dict[str, str]  # driver_ref -> team_ref
    ratings: Ratings
    rain_probability: float
    track: TrackProfile
    safety_car_rate: float
    grid_source: GridSource = "official"


@dataclass(frozen=True)
class SimulationResult:
    finish_matrix: npt.NDArray[np.int64]  # (n, drivers): finishing position, DNFs at the back
    dnf_matrix: npt.NDArray[np.bool_]  # (n, drivers)
    driver_order: list[str]  # column order (grid order)
