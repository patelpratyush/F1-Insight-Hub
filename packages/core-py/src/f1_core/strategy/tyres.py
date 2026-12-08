"""Tyre compounds and their pace/degradation model."""

from dataclasses import dataclass
from typing import Literal

from f1_core.race_sim import TrackProfile

Compound = Literal["SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"]
DRY_COMPOUNDS: frozenset[str] = frozenset({"SOFT", "MEDIUM", "HARD"})


@dataclass(frozen=True)
class TyreModel:
    compound: Compound
    base_delta_s: float  # pace offset on a fresh tyre vs the base lap time
    deg_per_lap_s: float  # linear wear per lap of tyre age
    cliff_lap: int | None  # after this age the tyre falls off (CLIFF_S_PER_LAP extra per lap)


def default_tyre_models(track: TrackProfile) -> dict[Compound, TyreModel]:
    """Typical relative pace. Wear scales 0.25x (deg_severity 0) to 1.75x (deg_severity 1) and
    tyre life (the cliff) shortens by the same factor."""
    scale = 0.25 + 1.5 * track.deg_severity

    def tyre(compound: Compound, delta: float, deg: float, cliff: int | None) -> TyreModel:
        return TyreModel(
            compound, delta, deg * scale, None if cliff is None else round(cliff / scale)
        )

    return {
        "SOFT": tyre("SOFT", 0.0, 0.07, 20),
        "MEDIUM": tyre("MEDIUM", 0.5, 0.045, 32),
        "HARD": tyre("HARD", 0.9, 0.025, 45),
        "INTERMEDIATE": tyre("INTERMEDIATE", 0.0, 0.05, 30),
        "WET": tyre("WET", 1.5, 0.03, None),
    }
