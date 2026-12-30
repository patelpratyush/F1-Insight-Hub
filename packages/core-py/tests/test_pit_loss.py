from f1_core.strategy.pit_loss import RaceLap, measure_pit_loss


def race(
    cars: int = 12, laps: int = 30, loss: float = 22.0, slow: dict[int, float] | None = None
) -> tuple[list[RaceLap], list[tuple[str, int]]]:
    """Every car stops once, on laps 8 to 19: 5 s of the loss on the way in, the rest going out."""
    times, stops = [], []
    for c in range(cars):
        stop = 8 + c
        stops.append((str(c), stop))
        for lap in range(1, laps + 1):
            t = 90 + 0.05 * c + 0.02 * lap + (6 if lap == 1 else 0) + (slow or {}).get(lap, 0)
            t += 5 if lap == stop else loss - 5 if lap == stop + 1 else 0
            times.append(RaceLap(str(c), lap, t))
    return times, stops


def test_finds_the_time_a_stop_costs() -> None:
    found = measure_pit_loss(*race())
    assert found is not None
    assert abs(found.median_s - 22) < 0.1
    assert found.low_s <= found.median_s <= found.high_s and found.stops == 12


def test_stops_behind_a_safety_car_and_slow_ones_do_not_count() -> None:
    laps, stops = race(cars=16, laps=40, slow={12: 30, 13: 35, 14: 30})
    found = measure_pit_loss(laps, stops)
    assert found is not None
    assert abs(found.median_s - 22) < 0.1
    assert found.stops == 12  # those on laps 11 to 14 touch the slow laps
    laps = [
        RaceLap(x.driver, x.lap, x.time_s + 60) if x == laps[7] else x for x in laps if x.time_s
    ]
    again = measure_pit_loss(laps, stops)
    assert again is not None and abs(again.median_s - 22) < 0.1


def test_says_nothing_when_there_is_too_little_to_go_on() -> None:
    laps, stops = race()
    assert measure_pit_loss([], stops) is None
    assert measure_pit_loss(laps, stops[:5]) is None
    assert measure_pit_loss([RaceLap("0", 8, 95.0)], [("0", 8)]) is None  # no lap without a stop
    assert measure_pit_loss([x for x in laps if x.lap in (8, 9, 10)], stops) is None
    gaps = [RaceLap(x.driver, x.lap, None if x.lap % 2 else x.time_s) for x in laps]
    assert measure_pit_loss(gaps, stops) is None


def test_a_race_where_stops_vary_wildly_is_not_used() -> None:
    laps, stops = race()
    uneven = [
        RaceLap(x.driver, x.lap, x.time_s + 1.4 * int(x.driver))
        if x.time_s and (x.driver, x.lap - 1) in stops
        else x
        for x in laps
    ]
    assert measure_pit_loss(uneven, stops) is None
