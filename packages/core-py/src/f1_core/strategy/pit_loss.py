"""What a pit stop really cost at a race, from its lap times.

A stop slows two laps: the one that ends in the pit lane and the one that starts there. Its cost is
those two laps minus two of the same driver's normal laps from around that time. Stops while the
field was slowed (safety car, virtual safety car, red flag, rain arriving) say nothing about a
normal stop and are left out, as are penalties, repairs and slow stops, by taking the median."""

from dataclasses import dataclass
from statistics import median, quantiles

NEARBY = 6  # laps either side to compare with
MIN_NORMAL = 3  # normal laps needed nearby
SLOWED = 1.04  # a lap the field ran this much slower than usual was not at racing speed
MIN_STOPS = 8  # fewer than this and one odd stop decides
MAX_SPREAD_S = 5.0  # the middle half of stops further apart than this: a wet or broken race
PLAUSIBLE_S = (10.0, 40.0)


@dataclass(frozen=True)
class RaceLap:
    driver: str
    lap: int
    time_s: float | None


@dataclass(frozen=True)
class PitLoss:
    median_s: float
    low_s: float  # the middle half of stops lies between these
    high_s: float
    stops: int


def measure_pit_loss(laps: list[RaceLap], stops: list[tuple[str, int]]) -> PitLoss | None:
    """`stops` are (driver, lap that ended in the pits). None when too few stops can be used."""
    times = {(x.driver, x.lap): x.time_s for x in laps if x.time_s is not None}
    if not times:
        return None
    pitted = {(d, n + i) for d, n in stops for i in (0, 1)}
    by_lap: dict[int, list[float]] = {}
    for (d, n), t in times.items():
        if (d, n) not in pitted:
            by_lap.setdefault(n, []).append(t)
    pace = {n: median(ts) for n, ts in by_lap.items()}
    if not pace:
        return None

    def racing(n: int) -> bool:
        around = [pace[k] for k in range(n - NEARBY, n + NEARBY + 1) if k in pace]
        # The quicker half of the laps nearby is racing speed, even beside a long safety car.
        return n in pace and n > 1 and pace[n] <= SLOWED * quantiles(around * 2, n=4)[0]

    costs = []
    for d, n in stops:
        two = [times.get((d, n)), times.get((d, n + 1))]
        if two[0] is None or two[1] is None or not (racing(n) and racing(n + 1)):
            continue
        normal = [
            times[(d, k)]
            for k in range(n - NEARBY, n + NEARBY + 2)
            if (d, k) in times and (d, k) not in pitted and racing(k)
        ]
        if len(normal) < MIN_NORMAL:
            continue
        cost = two[0] + two[1] - 2 * median(normal)
        if PLAUSIBLE_S[0] <= cost <= PLAUSIBLE_S[1]:
            costs.append(cost)
    if len(costs) < MIN_STOPS:
        return None
    low, mid, high = quantiles(costs, n=4, method="inclusive")
    return PitLoss(mid, low, high, len(costs)) if high - low <= MAX_SPREAD_S else None
