import json

import pytest
from f1_core.race_sim import MODEL_VERSION, NEUTRAL_TRACK, RaceContext, replay_run, run_inputs
from f1_core.ratings import Rating, Ratings
from f1_core.tracks import TRACK_PROFILES, track_profile

CTX = RaceContext(
    grid={"a": 1, "b": 2, "c": 3},
    teams={"a": "x", "b": "x", "c": "y"},
    ratings=Ratings(
        drivers={"a": Rating(0.4, 0.3, 30), "b": Rating(0.1, 0.3, 30), "z": Rating(9, 1, 1)},
        teams={"x": Rating(0.5, 0.3, 30), "y": Rating(0.0, 0.3, 30), "w": Rating(1, 1, 1)},
    ),
    rain_probability=0.35,
    track=NEUTRAL_TRACK,
    safety_car_rate=0.4,
)


def test_inputs_hold_everything_needed_and_only_the_field() -> None:
    inputs = run_inputs(CTX, n=1000, seed=5, grid_source="official")
    assert inputs["model_version"] == MODEL_VERSION
    assert inputs["seed"] == 5 and inputs["n"] == 1000 and inputs["grid_source"] == "official"
    assert set(inputs["ratings"]["drivers"]) == {"a", "b"}  # c unseen, z not racing
    assert set(inputs["ratings"]["teams"]) == {"x", "y"}
    assert json.loads(json.dumps(inputs)) == inputs


def test_replay_is_reproducible_through_json() -> None:
    inputs = json.loads(json.dumps(run_inputs(CTX, n=2000, seed=11, grid_source="predicted")))
    out = replay_run(inputs)
    stored = json.loads(json.dumps(out))
    assert replay_run(inputs) == stored
    drivers = stored["drivers"]
    assert [d["driver_ref"] for d in drivers] == ["a", "b", "c"]
    assert sum(d["win_prob"] for d in drivers) == pytest.approx(1.0, abs=1e-9)
    assert drivers[0]["position_ci95"][0] >= 1


def test_track_profiles_have_a_neutral_default() -> None:
    assert track_profile(None) == NEUTRAL_TRACK
    assert track_profile("nowhere") == NEUTRAL_TRACK
    monaco = track_profile("monaco")
    assert monaco.overtaking_difficulty > track_profile("monza").overtaking_difficulty
    for p in TRACK_PROFILES.values():
        for v in (p.overtaking_difficulty, p.power_sensitivity, p.deg_severity):
            assert 0.0 <= v <= 1.0
