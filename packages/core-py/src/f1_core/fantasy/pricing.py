"""Prices in integer tenths of a million: seeded from strength ratings, nudged by form."""

from collections.abc import Iterable
from statistics import median

from f1_core.fantasy.budget import Prices
from f1_core.fantasy.rules import ScoringRules

DRIVER_BOUNDS = (50, 300)
CONSTRUCTOR_BOUNDS = (80, 300)
MAX_MOVE = 5


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _price_field(
    refs: Iterable[str], strengths: dict[str, float], bounds: tuple[int, int]
) -> dict[str, int]:
    lo, hi = bounds
    field = sorted(set(refs))
    known = {r: strengths[r] for r in field if r in strengths}
    values = sorted(known.values())
    n = len(values)
    vmin, vmax = (values[0], values[-1]) if values else (0.0, 0.0)
    out: dict[str, int] = {}
    for r, v in known.items():
        below = sum(x < v for x in values)
        equal = sum(x == v for x in values)
        # Rank keeps the field spread out (so five stars never fit the budget); the raw
        # strength keeps big gaps between drivers visible in the price.
        rank = (below + (equal - 1) / 2) / (n - 1) if n > 1 else 0.5
        scaled = (v - vmin) / (vmax - vmin) if vmax > vmin else 0.5
        out[r] = round(lo + (hi - lo) * (rank + scaled) / 2)
    fallback = round(median(out.values())) if out else (lo + hi) // 2
    return {r: out.get(r, fallback) for r in field}


def initial_prices(
    strengths: dict[str, float], drivers: Iterable[str], constructors: Iterable[str]
) -> Prices:
    """`strengths` maps driver and constructor refs to a rating mean (e.g. Elo mu). Refs
    without a strength (rookies, new teams) get the median price of their field."""
    return Prices(
        drivers=_price_field(drivers, strengths, DRIVER_BOUNDS),
        constructors=_price_field(constructors, strengths, CONSTRUCTOR_BOUNDS),
    )


def _move(
    prices: dict[str, int], points: dict[str, float], scale: float, bounds: tuple[int, int]
) -> dict[str, int]:
    lo, hi = bounds
    out = dict(prices)
    for ref, price in prices.items():
        if ref not in points:
            continue
        target = round(lo + (hi - lo) * _clamp(points[ref] / scale, 0.0, 1.0))
        out[ref] = int(_clamp(price + _clamp(target - price, -MAX_MOVE, MAX_MOVE), lo, hi))
    return out


def update_prices(prices: Prices, recent_points: dict[str, float], rules: ScoringRules) -> Prices:
    """`recent_points` is each ref's rolling average of fantasy points. A driver averaging a
    pole-and-win haul is priced at the top bound; a constructor at twice that."""
    driver_scale = rules.race_points[0] + rules.qualifying_points[0]
    return Prices(
        drivers=_move(prices.drivers, recent_points, driver_scale, DRIVER_BOUNDS),
        constructors=_move(
            prices.constructors, recent_points, 2 * driver_scale, CONSTRUCTOR_BOUNDS
        ),
    )
