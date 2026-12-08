from dataclasses import replace

import pytest
from f1_core.race_sim import NEUTRAL_TRACK, TrackProfile
from f1_core.strategy import StrategyParams, default_tyre_models, lap_time

PARAMS = StrategyParams(total_laps=57)


def t(compound: str, age: int, params: StrategyParams = PARAMS) -> float:
    return lap_time(params, compound, tyre_age=age, fuel_laps_remaining=0, traffic_penalty=0.0)  # type: ignore[arg-type]


def test_softer_tyre_is_faster_when_fresh_but_degrades_faster() -> None:
    assert t("SOFT", 0) < t("MEDIUM", 0) < t("HARD", 0)
    soft_wear = t("SOFT", 15) - t("SOFT", 0)
    medium_wear = t("MEDIUM", 15) - t("MEDIUM", 0)
    hard_wear = t("HARD", 15) - t("HARD", 0)
    assert soft_wear > medium_wear > hard_wear > 0


def test_cliff_makes_lap_time_jump_after_cliff_lap() -> None:
    cliff = PARAMS.tyres["SOFT"].cliff_lap
    assert cliff is not None
    before = t("SOFT", cliff) - t("SOFT", cliff - 1)
    after = t("SOFT", cliff + 1) - t("SOFT", cliff)
    assert after > before + 0.3


def test_fuel_and_traffic_add_time() -> None:
    base = t("MEDIUM", 5)
    heavy = lap_time(PARAMS, "MEDIUM", tyre_age=5, fuel_laps_remaining=50, traffic_penalty=0.0)
    assert heavy == pytest.approx(base + 50 * PARAMS.fuel_effect_s)
    assert lap_time(PARAMS, "MEDIUM", 5, 0, 0.7) == pytest.approx(base + 0.7)


def test_wrong_tyre_for_conditions_is_slow() -> None:
    wet = replace(PARAMS, wet=True)
    assert t("INTERMEDIATE", 0, wet) < t("SOFT", 0, wet)
    assert t("SOFT", 0) < t("INTERMEDIATE", 0)


def test_track_degradation_scales_tyre_wear() -> None:
    harsh = default_tyre_models(TrackProfile(0.5, 0.5, deg_severity=1.0))
    gentle = default_tyre_models(TrackProfile(0.5, 0.5, deg_severity=0.0))
    neutral = default_tyre_models(NEUTRAL_TRACK)
    assert (
        harsh["SOFT"].deg_per_lap_s > neutral["SOFT"].deg_per_lap_s > gentle["SOFT"].deg_per_lap_s
    )
