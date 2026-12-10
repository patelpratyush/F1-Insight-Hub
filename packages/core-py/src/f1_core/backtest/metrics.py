"""Probabilistic forecast scores."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

EPS = 1e-6  # clip for log loss so a confident miss is finite


def brier(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    """Mean squared error of probabilities against 0/1 outcomes (0 perfect, 1 worst)."""
    return sum((p - o) ** 2 for p, o in zip(probs, outcomes, strict=True)) / len(probs)


def log_loss(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    total = 0.0
    for p, o in zip(probs, outcomes, strict=True):
        p = min(1 - EPS, max(EPS, p))
        total -= math.log(p) if o else math.log(1 - p)
    return total / len(probs)


def spearman(predicted_order: Sequence[str], actual_order: Sequence[str]) -> float:
    """Rank correlation over the items present in both orders (0 when fewer than two)."""
    common = [x for x in predicted_order if x in set(actual_order)]
    n = len(common)
    if n < 2:
        return 0.0
    actual = [x for x in actual_order if x in set(common)]
    rank = {x: i for i, x in enumerate(actual)}
    d2 = sum((i - rank[x]) ** 2 for i, x in enumerate(common))
    return 1 - 6 * d2 / (n * (n * n - 1))


@dataclass(frozen=True)
class CalibrationBin:
    lo: float
    hi: float
    count: int
    mean_predicted: float | None
    observed_rate: float | None


def calibration_bins(
    probs: Sequence[float], outcomes: Sequence[int], bins: int = 10
) -> list[CalibrationBin]:
    members: list[list[tuple[float, int]]] = [[] for _ in range(bins)]
    for p, o in zip(probs, outcomes, strict=True):
        members[min(bins - 1, int(p * bins))].append((p, o))
    return [
        CalibrationBin(
            lo=i / bins,
            hi=(i + 1) / bins,
            count=len(m),
            mean_predicted=sum(p for p, _ in m) / len(m) if m else None,
            observed_rate=sum(o for _, o in m) / len(m) if m else None,
        )
        for i, m in enumerate(members)
    ]
