import math

import pytest
from f1_core.backtest import brier, calibration_bins, log_loss, spearman


def test_brier_perfect_and_worst() -> None:
    assert brier([1.0], [1]) == 0.0 and brier([0.0], [1]) == 1.0
    assert brier([0.5, 0.5], [1, 0]) == pytest.approx(0.25)


def test_log_loss_is_clipped_and_ordered() -> None:
    assert log_loss([0.9], [1]) == pytest.approx(-math.log(0.9))
    assert math.isfinite(log_loss([0.0], [1]))
    assert log_loss([0.9], [1]) < log_loss([0.5], [1])


def test_spearman_identity_and_reverse() -> None:
    order = ["a", "b", "c", "d"]
    assert spearman(order, order) == pytest.approx(1.0)
    assert spearman(order, order[::-1]) == pytest.approx(-1.0)
    # only common drivers count; fewer than two gives 0 (undefined)
    assert spearman(["a", "x", "b"], ["a", "b", "y"]) == pytest.approx(1.0)
    assert spearman(["a"], ["a"]) == 0.0


def test_calibration_bins_sum_to_total() -> None:
    probs = [0.05, 0.15, 0.15, 0.95, 1.0, 0.0]
    outcomes = [0, 0, 1, 1, 1, 0]
    bins = calibration_bins(probs, outcomes, bins=10)
    assert len(bins) == 10
    assert sum(b.count for b in bins) == len(probs)
    top = bins[-1]
    assert (top.count, top.observed_rate) == (2, 1.0)
    assert bins[1].mean_predicted == pytest.approx(0.15) and bins[1].observed_rate == 0.5
    assert bins[5].count == 0 and bins[5].observed_rate is None
