from f1_core.telemetry.sectors import LapSummary, color_sectors, is_valid_lap


def summary(
    driver: str,
    lap: int,
    s1: int | None = 30000,
    s2: int | None = 30000,
    s3: int | None = 30000,
    *,
    pit_in: bool = False,
    pit_out: bool = False,
    deleted: bool = False,
    lap_time: int | None = -1,
) -> LapSummary:
    if lap_time == -1:
        lap_time = None if None in (s1, s2, s3) else (s1 or 0) + (s2 or 0) + (s3 or 0)
    return LapSummary(
        driver_ref=driver,
        lap_number=lap,
        lap_time_ms=lap_time,
        s1_ms=s1,
        s2_ms=s2,
        s3_ms=s3,
        is_pit_in=pit_in,
        is_pit_out=pit_out,
        deleted=deleted,
        compound="SOFT",
    )


def test_in_and_out_laps_are_invalid() -> None:
    assert is_valid_lap(summary("ver", 1))
    assert not is_valid_lap(summary("ver", 1, pit_in=True))
    assert not is_valid_lap(summary("ver", 1, pit_out=True))
    assert not is_valid_lap(summary("ver", 1, deleted=True))
    assert not is_valid_lap(summary("ver", 1, lap_time=None))


def test_overall_best_sector_is_purple_and_personal_green() -> None:
    laps = [
        summary("ver", 1, 30000, 31000, 32000),
        summary("ver", 2, 29000, 31500, 31900),
        summary("ham", 1, 29500, 30500, 32500),
    ]
    c = color_sectors(laps)
    assert c[("ver", 1)] == ("green", "green", "green")
    assert c[("ver", 2)] == ("purple", "yellow", "purple")
    assert c[("ham", 1)] == ("green", "purple", "green")


def test_invalid_laps_are_excluded_from_bests() -> None:
    laps = [
        summary("ver", 1, 30000, 30000, 30000),
        summary("ver", 2, 28000, 28000, 28000, deleted=True),
        summary("ver", 3, 29000, 29000, 29000),
    ]
    c = color_sectors(laps)
    # The deleted lap never sets a best, so lap 3 is the purple one.
    assert c[("ver", 3)] == ("purple", "purple", "purple")
    assert c[("ver", 1)] == ("green", "green", "green")
    # Invalid laps are still coloured against the bests that exist.
    assert c[("ver", 2)] == ("purple", "purple", "purple")


def test_invalid_lap_slower_than_bests_is_yellow() -> None:
    laps = [summary("ver", 1), summary("ver", 2, 31000, 31000, 31000, pit_in=True)]
    assert color_sectors(laps)[("ver", 2)] == ("yellow", "yellow", "yellow")


def test_personal_best_is_chronological_by_lap_number() -> None:
    laps = [summary("ver", 2, 29000, 30000, 30000), summary("ver", 1, 30000, 30000, 30000)]
    c = color_sectors(laps)
    assert c[("ver", 1)][0] == "green"
    assert c[("ver", 2)][0] == "purple"


def test_missing_sector_is_none_not_yellow() -> None:
    laps = [summary("ver", 1), summary("ver", 2, 31000, None, 31000)]
    assert color_sectors(laps)[("ver", 2)] == ("yellow", "none", "yellow")


def test_driver_with_no_valid_laps_returns_all_none() -> None:
    laps = [
        summary("ver", 1),
        summary("sar", 1, pit_out=True),
        summary("sar", 2, deleted=True),
        summary("sar", 3, None, None, None),
    ]
    c = color_sectors(laps)
    assert c[("sar", 1)] == c[("sar", 2)] == c[("sar", 3)] == ("none", "none", "none")


def test_no_laps_gives_empty_mapping() -> None:
    assert color_sectors([]) == {}
