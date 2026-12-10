import pytest
from f1_core.strategy import Stint, Strategy, StrategyError, validate_strategy


@pytest.mark.parametrize(
    ("stints", "code"),
    [
        ([Stint("SOFT", 0), Stint("HARD", 57)], "EMPTY_STINT"),
        ([Stint("SOFT", 57), Stint("HARD", 0)], "EMPTY_STINT"),
        ([Stint("SOFT", -3), Stint("HARD", 60)], "EMPTY_STINT"),
        ([Stint("SOFT", 30), Stint("SOFT", 27)], "NEEDS_TWO_COMPOUNDS"),
        ([Stint("SOFT", 30), Stint("INTERMEDIATE", 27)], "NEEDS_TWO_COMPOUNDS"),
        ([Stint("SOFT", 57)], "NEEDS_TWO_COMPOUNDS"),
        ([Stint("SOFT", 30), Stint("HARD", 20)], "LAP_COUNT_MISMATCH"),
        ([], "LAP_COUNT_MISMATCH"),
        ([Stint("SOFT", 10)] * 7, "TOO_MANY_STOPS"),
    ],
)
def test_invalid_strategies_rejected(stints: list[Stint], code: str) -> None:
    with pytest.raises(StrategyError) as exc:
        validate_strategy(Strategy(stints), total_laps=57, wet=False)
    assert exc.value.code == code
    assert exc.value.message
    assert str(exc.value) == exc.value.message


def test_valid_dry_strategies_pass() -> None:
    validate_strategy(Strategy([Stint("MEDIUM", 27), Stint("HARD", 30)]), 57, wet=False)
    validate_strategy(Strategy([Stint("SOFT", 10)] * 5 + [Stint("HARD", 7)]), 57, wet=False)


def test_wet_race_allows_single_compound() -> None:
    validate_strategy(Strategy([Stint("INTERMEDIATE", 57)]), total_laps=57, wet=True)
    validate_strategy(Strategy([Stint("WET", 20), Stint("WET", 37)]), total_laps=57, wet=True)
