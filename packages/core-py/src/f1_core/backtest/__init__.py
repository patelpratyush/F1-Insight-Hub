"""Walk-forward backtest of the prediction model and its CI gate."""

from f1_core.backtest.metrics import CalibrationBin, brier, calibration_bins, log_loss, spearman
from f1_core.backtest.runner import (
    BacktestReport,
    Baseline,
    GateResult,
    GroupMetrics,
    ModelFn,
    RaceData,
    RaceInputs,
    SeasonData,
    SeasonResult,
    check_gate,
    default_model,
    walk_forward,
)

__all__ = [
    "BacktestReport",
    "Baseline",
    "CalibrationBin",
    "GateResult",
    "GroupMetrics",
    "ModelFn",
    "RaceData",
    "RaceInputs",
    "SeasonData",
    "SeasonResult",
    "brier",
    "calibration_bins",
    "check_gate",
    "default_model",
    "log_loss",
    "spearman",
    "walk_forward",
]
