from f1_core.race_sim import NEUTRAL_TRACK
from f1_core.tracks import RACE_LAPS, TRACK_PROFILES, track_profile


def test_every_profiled_circuit_has_a_plausible_race_length() -> None:
    assert RACE_LAPS.keys() == TRACK_PROFILES.keys()
    assert all(44 <= laps <= 78 for laps in RACE_LAPS.values())


def test_unknown_circuits_are_neutral() -> None:
    assert track_profile("nowhere") == track_profile(None) == NEUTRAL_TRACK
