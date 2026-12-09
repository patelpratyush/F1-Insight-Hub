"""Walk-forward backtest: each race is predicted only from data available before it."""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from f1_core.backtest.metrics import CalibrationBin, brier, calibration_bins, log_loss, spearman
from f1_core.race_sim import (
    DEFAULT_SAFETY_CAR_RATE,
    DriverPrediction,
    RaceContext,
    simulate_race,
    summarize,
)
from f1_core.ratings import (
    REGULATION_RESETS,
    Entry,
    RaceOutcome,
    RatingParams,
    Ratings,
    apply_round,
    new_season_prior,
)
from f1_core.tracks import track_profile

GATE_BRIER_TOLERANCE = 0.02  # Brier(win) may worsen by at most 2% relative to the baseline


@dataclass(frozen=True)
class RaceData:
    season: int
    round: int
    circuit_ref: str | None
    qualifying: list[Entry]
    race: list[Entry]
    rain_probability: float


@dataclass(frozen=True)
class SeasonData:
    season: int
    races: list[RaceData]


@dataclass(frozen=True)
class RaceInputs:
    """What a model may see before the race: no results."""

    season: int
    round: int
    grid: dict[str, int]
    teams: dict[str, str]
    rain_probability: float
    circuit_ref: str | None


ModelFn = Callable[[Ratings, RaceInputs, int, int], list[DriverPrediction]]


def default_model(
    ratings: Ratings, inputs: RaceInputs, n: int, seed: int
) -> list[DriverPrediction]:
    ctx = RaceContext(
        grid=inputs.grid,
        teams=inputs.teams,
        ratings=ratings,
        rain_probability=inputs.rain_probability,
        track=track_profile(inputs.circuit_ref),
        safety_car_rate=DEFAULT_SAFETY_CAR_RATE,
    )
    return summarize(simulate_race(ctx, n=n, seed=seed))


@dataclass(frozen=True)
class GroupMetrics:
    brier_win: float
    brier_podium: float
    log_loss_win: float
    rank_corr: float  # mean per-race Spearman of expected position vs classified order
    n_races: int


@dataclass(frozen=True)
class SeasonResult:
    season: int
    reset: bool
    metrics: GroupMetrics


@dataclass(frozen=True)
class BacktestReport:
    seasons: list[SeasonResult]
    groups: dict[str, GroupMetrics]  # "normal" and "reset"
    calibration: list[CalibrationBin]  # win probability


@dataclass
class _Acc:
    win_p: list[float] = field(default_factory=list)
    win_o: list[int] = field(default_factory=list)
    pod_p: list[float] = field(default_factory=list)
    pod_o: list[int] = field(default_factory=list)
    corr: list[float] = field(default_factory=list)

    def metrics(self) -> GroupMetrics:
        if not self.corr:
            return GroupMetrics(0.0, 0.0, 0.0, 0.0, 0)
        return GroupMetrics(
            brier_win=brier(self.win_p, self.win_o),
            brier_podium=brier(self.pod_p, self.pod_o),
            log_loss_win=log_loss(self.win_p, self.win_o),
            rank_corr=sum(self.corr) / len(self.corr),
            n_races=len(self.corr),
        )


def _inputs(r: RaceData) -> RaceInputs:
    source = r.qualifying or r.race
    ordered = sorted(
        source,
        key=lambda e: (
            (e.position if r.qualifying else e.grid) is None,
            (e.position if r.qualifying else e.grid) or 0,
            e.driver_ref,
        ),
    )
    teams = {e.driver_ref: e.team_ref for e in r.race}
    teams |= {e.driver_ref: e.team_ref for e in r.qualifying if e.driver_ref not in teams}
    return RaceInputs(
        season=r.season,
        round=r.round,
        grid={e.driver_ref: i + 1 for i, e in enumerate(ordered) if e.driver_ref in teams},
        teams=teams,
        rain_probability=r.rain_probability,
        circuit_ref=r.circuit_ref,
    )


def walk_forward(
    seasons: list[SeasonData],
    model: ModelFn,
    n_sims: int,
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
) -> BacktestReport:
    ratings = Ratings({}, {})
    groups = {"normal": _Acc(), "reset": _Acc()}
    results: list[SeasonResult] = []
    for i, season in enumerate(sorted(seasons, key=lambda s: s.season)):
        if i:
            ratings = new_season_prior(ratings, params, season.season)
        reset = season.season in REGULATION_RESETS
        acc = _Acc()
        for r in sorted(season.races, key=lambda r: r.round):
            if not any(e.position is not None for e in r.race):
                continue  # not run (or no results): nothing to score or learn
            inputs = _inputs(r)
            preds = model(ratings, inputs, n_sims, season.season * 100 + r.round)
            finish = {e.driver_ref: e.position for e in r.race}
            for target in (acc, groups["reset" if reset else "normal"]):
                for p in preds:
                    pos = finish.get(p.driver_ref)
                    target.win_p.append(p.win_prob)
                    target.win_o.append(int(pos == 1))
                    target.pod_p.append(p.podium_prob)
                    target.pod_o.append(int(pos is not None and pos <= 3))
                predicted = [p.driver_ref for p in sorted(preds, key=lambda p: p.expected_position)]
                actual = [
                    e.driver_ref
                    for e in sorted(r.race, key=lambda e: e.position or 0)
                    if e.position is not None
                ]
                target.corr.append(spearman(predicted, actual))
            ratings = apply_round(
                ratings,
                RaceOutcome(r.season, r.round, r.qualifying),
                RaceOutcome(r.season, r.round, r.race),
                params,
            )
        results.append(SeasonResult(season.season, reset, acc.metrics()))
    all_p = groups["normal"].win_p + groups["reset"].win_p
    all_o = groups["normal"].win_o + groups["reset"].win_o
    return BacktestReport(
        seasons=results,
        groups={k: v.metrics() for k, v in groups.items()},
        calibration=calibration_bins(all_p, all_o),
    )


@dataclass(frozen=True)
class Baseline:
    model_version: str
    groups: dict[str, GroupMetrics]
    rank_corr_floor: dict[str, float]

    def to_json(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "groups": {k: asdict(v) for k, v in self.groups.items()},
            "rank_corr_floor": self.rank_corr_floor,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "Baseline":
        return cls(
            model_version=data["model_version"],
            groups={k: GroupMetrics(**v) for k, v in data["groups"].items()},
            rank_corr_floor=dict(data["rank_corr_floor"]),
        )


@dataclass(frozen=True)
class GateResult:
    ok: bool
    reasons: list[str]


def check_gate(groups: Mapping[str, GroupMetrics], baseline: Baseline) -> GateResult:
    """Every baseline group: Brier(win) within +2% relative, rank correlation >= floor."""
    reasons: list[str] = []
    for name, base in baseline.groups.items():
        got = groups[name]
        limit = base.brier_win * (1 + GATE_BRIER_TOLERANCE)
        if got.brier_win > limit:
            reasons.append(
                f"{name}: brier_win {got.brier_win:.5f} worse than {limit:.5f} (baseline +2%)"
            )
        floor = baseline.rank_corr_floor[name]
        if got.rank_corr < floor:
            reasons.append(f"{name}: rank_corr {got.rank_corr:.4f} below floor {floor:.4f}")
    return GateResult(ok=not reasons, reasons=reasons)
