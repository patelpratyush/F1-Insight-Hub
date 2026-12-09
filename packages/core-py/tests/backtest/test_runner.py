from f1_core.backtest import (
    Baseline,
    GroupMetrics,
    RaceData,
    RaceInputs,
    SeasonData,
    check_gate,
    default_model,
    walk_forward,
)
from f1_core.race_sim import DriverPrediction
from f1_core.ratings import Entry, Ratings

FIELD = [("a", "x"), ("b", "x"), ("c", "y"), ("d", "y"), ("e", "z"), ("f", "z")]


def race(season: int, rnd: int, extra: str | None = None) -> RaceData:
    field = FIELD + ([(extra, "z")] if extra else [])
    entries = [Entry(d, t, i + 1, i + 1, None) for i, (d, t) in enumerate(field)]
    return RaceData(season, rnd, None, qualifying=entries, race=entries, rain_probability=0.0)


def test_walk_forward_never_uses_future_data() -> None:
    # race k brings a driver nobody has seen; the model must never know rookies of race >= k
    seasons = [
        SeasonData(2021, [race(2021, r, f"rookie{r}") for r in (1, 2, 3)]),
        SeasonData(2022, [race(2022, r, f"rookie{r + 3}") for r in (1, 2)]),
    ]
    seen: list[tuple[int, int]] = []

    def spy(ratings: Ratings, inputs: RaceInputs, n: int, seed: int) -> list[DriverPrediction]:
        k = (inputs.season - 2021) * 3 + inputs.round
        future = {f"rookie{j}" for j in range(k, 6)}
        assert not future & set(ratings.drivers)
        assert set(inputs.grid) == {d for d, _ in FIELD} | {f"rookie{k}"}
        seen.append((inputs.season, inputs.round))
        return default_model(ratings, inputs, n, seed)

    report = walk_forward(seasons, spy, n_sims=200)
    assert seen == [(2021, 1), (2021, 2), (2021, 3), (2022, 1), (2022, 2)]
    assert [s.season for s in report.seasons] == [2021, 2022]
    assert report.seasons[1].reset and not report.seasons[0].reset  # 2022 is a reset season
    assert report.groups["normal"].n_races == 3 and report.groups["reset"].n_races == 2


def test_report_includes_calibration_bins_that_sum_to_total() -> None:
    seasons = [SeasonData(2019, [race(2019, r) for r in range(1, 6)])]
    report = walk_forward(seasons, default_model, n_sims=500)
    assert sum(b.count for b in report.calibration) == 5 * len(FIELD)
    m = report.groups["normal"]
    assert 0 <= m.brier_win <= 1 and -1 <= m.rank_corr <= 1
    # identical results every race: later races are predicted well
    assert m.rank_corr > 0
    assert report.groups["reset"].n_races == 0


def test_races_without_results_are_skipped() -> None:
    empty = RaceData(2019, 2, None, qualifying=[], race=[], rain_probability=0.0)
    report = walk_forward([SeasonData(2019, [race(2019, 1), empty])], default_model, n_sims=100)
    assert report.groups["normal"].n_races == 1


BASE = Baseline(
    model_version="1.0.0",
    groups={
        "normal": GroupMetrics(
            brier_win=0.040, brier_podium=0.1, log_loss_win=0.2, rank_corr=0.6, n_races=100
        ),
        "reset": GroupMetrics(
            brier_win=0.045, brier_podium=0.1, log_loss_win=0.2, rank_corr=0.5, n_races=60
        ),
    },
    rank_corr_floor={"normal": 0.55, "reset": 0.45},
)


def metrics(brier: float, corr: float) -> GroupMetrics:
    return GroupMetrics(
        brier_win=brier, brier_podium=0.1, log_loss_win=0.2, rank_corr=corr, n_races=10
    )


def test_gate_fails_when_brier_worsens_over_two_percent() -> None:
    result = check_gate({"normal": metrics(0.0409, 0.6), "reset": metrics(0.045, 0.5)}, BASE)
    assert not result.ok
    assert any("normal" in r and "brier" in r for r in result.reasons)
    low = check_gate({"normal": metrics(0.04, 0.5), "reset": metrics(0.045, 0.5)}, BASE)
    assert not low.ok and any("rank" in r for r in low.reasons)


def test_gate_passes_on_small_noise() -> None:
    result = check_gate({"normal": metrics(0.0405, 0.58), "reset": metrics(0.0455, 0.46)}, BASE)
    assert result.ok and result.reasons == []


def test_baseline_round_trips_through_json() -> None:
    assert Baseline.from_json(BASE.to_json()) == BASE
