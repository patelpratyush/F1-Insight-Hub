import pytest
from f1_core.circuits import CIRCUIT_SETTINGS, circuit_setting
from f1_core.telemetry.circuit import Corner
from f1_core.telemetry.turns import _TURNS, Turn, number_corners, official_turns
from f1_core.tracks import TRACK_PROFILES

COUNTS = {"monaco": 19, "monza": 11, "yas_marina": 16, "silverstone": 18, "suzuka": 18}


def corner(number: int, start: float, apex: float, end: float) -> Corner:
    return Corner(number, start, apex, end, "left", 60, 50)


@pytest.mark.parametrize("ref", sorted(_TURNS))
def test_every_listed_circuit_has_each_turn_once_in_order(ref: str) -> None:
    length, turns = _TURNS[ref]
    numbers = [n for n, _ in turns]
    assert sorted(set(numbers)) == list(range(1, COUNTS[ref] + 1))
    assert numbers == sorted(numbers)
    metres = [m for _, m in turns]
    assert metres == sorted(metres) and metres[0] > 0 and metres[-1] < length


def test_turns_scale_with_the_line_and_a_changed_layout_has_none() -> None:
    assert official_turns("monza", 5749)[0] == Turn(1, 888)
    assert official_turns("monza", 5749 * 1.01)[0].at_m == pytest.approx(896.9, abs=0.1)
    assert official_turns("monza", 5400) == ()
    assert official_turns("unknown", 5749) == official_turns(None, 5749) == ()


def test_corners_take_the_turns_inside_them_and_kinks_take_none() -> None:
    corners = [corner(1, 100, 150, 220), corner(2, 400, 450, 500), corner(3, 980, 990, 5)]
    turns = [Turn(1, 150), Turn(2, 215), Turn(3, 300), Turn(4, 470), Turn(5, 2)]
    assert number_corners(corners, turns, 1000) == [[1, 2], [4], [5]]
    assert number_corners(corners, [], 1000) == [[], [], []]
    assert number_corners([], turns, 1000) == []


def test_every_circuit_in_the_model_has_a_setting() -> None:
    assert set(TRACK_PROFILES) <= set(CIRCUIT_SETTINGS)
    monaco = circuit_setting("monaco")
    assert monaco is not None and (monaco.kind, monaco.surroundings) == ("street", "urban")
    assert circuit_setting("nowhere") is None
