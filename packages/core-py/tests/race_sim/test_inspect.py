import numpy as np
import pytest
from f1_core.race_sim import (
    NEUTRAL_TRACK,
    RaceContext,
    replay_run,
    run_inputs,
    summarize,
)
from f1_core.race_sim.inspect import (
    ModelVersionError,
    context_of,
    explain_run,
    matches,
    view_run,
    view_simulation,
)
from f1_core.ratings import Rating, Ratings


def inputs(n: int = 3000) -> dict[str, object]:
    ctx = RaceContext(
        grid={"fast": 1, "mate": 4, "quick": 2, "slow": 3, "rookie": 5},
        teams={"fast": "a", "mate": "a", "quick": "b", "slow": "c", "rookie": "new"},
        ratings=Ratings(
            drivers={
                "fast": Rating(1.0, 0.3, 40),
                "mate": Rating(-0.2, 0.3, 40),
                "quick": Rating(0.6, 0.3, 40),
                "slow": Rating(-0.8, 0.3, 40),
            },
            teams={"a": Rating(0.8, 0.3, 40), "b": Rating(0.2, 0.3, 40), "c": Rating(-1, 0.3, 40)},
        ),
        rain_probability=0.1,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.4,
    )
    return run_inputs(ctx, n=n, seed=11, grid_source="official")


def test_view_is_the_published_run_counted_up() -> None:
    stored = replay_run(inputs())["drivers"]
    result = view_run(inputs())
    assert matches(result, stored)
    view = view_simulation(result)
    last = view.checkpoints[-1]
    assert [c.n for c in view.checkpoints] == [10, 25, 50, 100, 250, 500, 1000, 2500, 3000]
    for i, ref in enumerate(view.drivers):
        row = next(r for r in stored if r["driver_ref"] == ref)
        assert last.finishes[i][0] / last.n == pytest.approx(row["win_prob"])
        assert last.retirements[i] / last.n == pytest.approx(row["dnf_prob"])
        assert sum(last.finishes[i]) + last.retirements[i] == last.n


def test_samples_are_whole_races_with_retirements_at_the_back() -> None:
    result = view_run(inputs(200))
    view = view_simulation(result, samples=30)
    assert len(view.samples) == 30
    for i, race in enumerate(view.samples):
        assert sorted(race.order) == list(range(5))
        assert set(race.order[len(race.order) - len(race.retired) :]) == set(race.retired)
        assert result.finish_matrix[i][race.order[0]] == 1


def test_a_different_output_or_model_is_noticed() -> None:
    result = view_run(inputs(500))
    stored = replay_run(inputs(500))["drivers"]
    stored[0]["win_prob"] += 0.01
    assert not matches(result, stored)
    assert not matches(result, stored[1:])
    with pytest.raises(ModelVersionError):
        context_of({**inputs(), "model_version": "0.9.0"})


def test_contributions_add_up_to_pace_and_describe_the_model() -> None:
    rows = {e.driver_ref: e for e in explain_run(inputs())}
    for e in rows.values():
        assert e.team + e.driver + e.grid == pytest.approx(e.pace)
    assert np.isclose(sum(e.pace for e in rows.values()), 0)
    assert rows["fast"].team == pytest.approx(rows["mate"].team)
    assert rows["fast"].grid > rows["quick"].grid > rows["slow"].grid
    assert rows["rookie"].races_seen == 0 and rows["fast"].races_seen == 40


def test_what_ifs_move_the_right_way_and_share_the_same_races() -> None:
    rows = {e.driver_ref: e for e in explain_run(inputs())}
    fast, slow = rows["fast"], rows["slow"]
    assert fast.average_team.win_prob < fast.base.win_prob
    assert fast.average_driver.expected_position > fast.base.expected_position
    assert fast.no_grid.win_prob < fast.base.win_prob  # loses pole
    assert slow.average_team.expected_position < slow.base.expected_position
    # Same seed as the published run, so the baseline is that run and not a fresh estimate.
    stored = {p.driver_ref: p for p in summarize(view_run(inputs()))}
    assert fast.base.win_prob == stored["fast"].win_prob


def test_swapping_in_a_drivers_own_values_changes_nothing() -> None:
    """The counterfactual machinery itself adds no noise: an average driver is unmoved."""
    ctx = RaceContext(
        grid={"p": 1, "q": 2},
        teams={"p": "a", "q": "b"},
        ratings=Ratings(
            drivers={"p": Rating(0.4, 0.3, 40), "q": Rating(0.4, 0.3, 40)},
            teams={"a": Rating(0.1, 0.3, 40), "b": Rating(0.1, 0.3, 40)},
        ),
        rain_probability=0,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.5,
    )
    for e in explain_run(run_inputs(ctx, n=1000, seed=3, grid_source="official")):
        assert e.average_team == e.base == e.average_driver
