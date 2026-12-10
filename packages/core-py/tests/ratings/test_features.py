import pytest
from f1_core.ratings import dnf_reason


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("Finished", None),
        ("+1 Lap", None),
        ("+12 Laps", None),
        ("Lapped", None),
        (None, None),
        ("Engine", "mechanical"),
        ("Gearbox", "mechanical"),
        ("Power Unit", "mechanical"),
        ("Hydraulics", "mechanical"),
        ("Accident", "accident"),
        ("Collision", "accident"),
        ("Collision damage", "accident"),
        ("Spun off", "accident"),
        ("Retired", "other"),
        ("Disqualified", "other"),
        ("Did not start", "other"),
    ],
)
def test_dnf_reason_from_status(status: str | None, reason: str | None) -> None:
    assert dnf_reason(status) == reason
