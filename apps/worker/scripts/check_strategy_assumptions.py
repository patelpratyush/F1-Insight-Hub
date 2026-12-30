"""Compares the strategy model's settings with real race laps. Reads only; changes nothing.

    DATABASE_URL=... uv run python apps/worker/scripts/check_strategy_assumptions.py

Tyre wear and the gap between compounds come from one regression per dry race:
lap time = driver + lap number + compound + wear of that compound x tyre age. The lap number term
takes up fuel burn and the track getting quicker, which every car shares.
docs/3d-experience/STRATEGY_MODEL.md has the last results and what they mean.
"""

import asyncio
import os
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from f1_db.session import make_engine
from sqlalchemy import text

DRY = ("SOFT", "MEDIUM", "HARD")
Tyre = tuple[str, int]  # compound, laps on it


@dataclass
class Race:
    laps: dict[str, dict[int, float]] = field(default_factory=lambda: defaultdict(dict))
    tyres: dict[tuple[str, int], Tyre] = field(default_factory=dict)
    stops: set[tuple[str, int]] = field(default_factory=set)

    def field_pace(self) -> dict[int, float]:
        """Median lap time of the field on each lap that at least five cars completed."""
        by_lap: dict[int, list[float]] = defaultdict(list)
        for driver in self.laps.values():
            for n, t in driver.items():
                by_lap[n].append(t)
        return {n: float(np.median(ts)) for n, ts in by_lap.items() if len(ts) >= 5}


async def load(url: str) -> dict[str, Race]:
    engine = make_engine(url)
    races: dict[str, Race] = defaultdict(Race)
    async with engine.connect() as c:
        for s, d, n, ms in await c.execute(
            text("SELECT race_session_id, driver_id, lap_number, lap_time_ms FROM laps")
        ):
            if ms:
                races[str(s)].laps[str(d)][n] = ms / 1000
        for s, d, n in await c.execute(
            text("SELECT race_session_id, driver_id, lap_number FROM pit_stops")
        ):
            races[str(s)].stops.add((str(d), n))
        for s, d, compound, first, last in await c.execute(
            text("SELECT race_session_id, driver_id, compound, lap_start, lap_end FROM stints")
        ):
            for n in range(first, (last or first) + 1):
                races[str(s)].tyres[(str(d), n)] = (compound, n - first)
    await engine.dispose()
    return {k: r for k, r in races.items() if len(r.field_pace()) >= 20}


def tyre_fit(race: Race) -> tuple[dict[str, float], dict[str, float], float] | None:
    """Wear per lap, fresh pace against the first compound used, and the unexplained noise."""
    pace = race.field_pace()
    normal = float(np.median(list(pace.values())))
    if sum(c not in DRY for c, _ in race.tyres.values()) > 20:
        return None  # a wet or mixed race
    rows: list[tuple[str, int, str, int, float]] = []
    for driver, laps in race.laps.items():
        for n, t in laps.items():
            compound, age = race.tyres.get((driver, n), ("", 0))
            clean = n in pace and pace[n] <= 1.04 * normal and t < 1.05 * pace[n]
            if compound in DRY and age >= 1 and n > 2 and clean and (driver, n) not in race.stops:
                rows.append((driver, n, compound, age, t))
    used = [c for c in DRY if sum(r[2] == c for r in rows) >= 80]
    rows = [r for r in rows if r[2] in used]
    if len(used) < 2 or len(rows) < 300:
        return None
    drivers = {d: i for i, d in enumerate(dict.fromkeys(r[0] for r in rows))}
    numbers = {n: i for i, n in enumerate(sorted({r[1] for r in rows}))}
    k = len(drivers) + len(numbers)
    x = np.zeros((len(rows), k + 2 * len(used)))
    for i, (driver, n, compound, age, _) in enumerate(rows):
        j = used.index(compound)
        x[i, drivers[driver]] = x[i, len(drivers) + numbers[n]] = 1
        x[i, k + j] = float(j > 0)
        x[i, k + len(used) + j] = age
    y = np.array([r[4] for r in rows])
    fit = np.linalg.lstsq(x, y, rcond=None)[0]
    keep = np.abs(y - x @ fit) < 3 * np.std(y - x @ fit)
    fit = np.linalg.lstsq(x[keep], y[keep], rcond=None)[0]
    noise = float(np.std(y[keep] - x[keep] @ fit))
    wear = {c: float(fit[k + len(used) + j]) for j, c in enumerate(used)}
    return wear, {c: float(fit[k + j]) for j, c in enumerate(used)}, noise


def stop_costs(race: Race) -> tuple[list[float], list[float]]:
    """What stops cost against the field over the same two laps: racing, then under a safety car."""
    pace = race.field_pace()
    normal = float(np.median(list(pace.values())))
    green, slow = [], []
    for driver, n in race.stops:
        laps = race.laps.get(driver, {})
        if n < 2 or any(k not in laps or k not in pace for k in (n, n + 1)):
            continue
        loss = laps[n] + laps[n + 1] - pace[n] - pace[n + 1]
        ratios = [pace[k] / normal for k in (n, n + 1)]
        if 8 < loss < 45 and max(ratios) <= 1.04:
            green.append(loss)
        elif 8 < loss < 45 and min(ratios) > 1.12:
            slow.append(loss)
    return green, slow


def line(name: str, values: list[float], model: str) -> str:
    low, mid, high = np.percentile(values, [25, 50, 75])
    return (
        f"{name:<34} {mid:6.3f}  ({low:6.3f} to {high:6.3f}, {len(values)} races)  model: {model}"
    )


async def main() -> None:
    races = await load(os.environ["DATABASE_URL"])
    wear: dict[str, list[float]] = defaultdict(list)
    gaps: dict[tuple[str, str], list[float]] = defaultdict(list)
    noise, saving = [], []
    for race in races.values():
        if fit := tyre_fit(race):
            for c, v in fit[0].items():
                wear[c].append(v)
            for a, b in (("SOFT", "MEDIUM"), ("MEDIUM", "HARD")):
                if a in fit[1] and b in fit[1]:
                    gaps[(a, b)].append(fit[1][b] - fit[1][a])
            noise.append(fit[2])
        green, slow = stop_costs(race)
        if len(green) >= 5 and len(slow) >= 3:
            saving.append(1 - float(np.median(slow) / np.median(green)))
    print("Median over races (middle half):")
    for c, default in (("SOFT", "0.070"), ("MEDIUM", "0.045"), ("HARD", "0.025")):
        print(line(f"wear, {c.lower()}, s per lap", wear[c], default))
    print(line("medium slower than soft, s", gaps[("SOFT", "MEDIUM")], "0.5"))
    print(line("hard slower than medium, s", gaps[("MEDIUM", "HARD")], "0.4"))
    print(line("unexplained lap to lap, s", noise, "0.25"))
    print(line("saving on a stop, safety car", saving, "0.40"))


if __name__ == "__main__":
    asyncio.run(main())
