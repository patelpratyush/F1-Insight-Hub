import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from f1_core.backtest import Baseline, check_gate, default_model, walk_forward
from f1_db.models import BacktestResult
from f1_worker.jobs.backtest_job import FIXTURE, load_fixture, parse_seasons, store_report
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_backtest

BASELINE = Path(__file__).resolve().parents[3] / "baselines" / "backtest_baseline.json"


def tiny_fixture(path: Path) -> Path:
    rows = []
    for rnd in (1, 2):
        for i, (d, t) in enumerate([("a", "x"), ("b", "x"), ("c", "y")]):
            retired = rnd == 2 and d == "c"
            rows.append(
                dict(season=2021, round=rnd, circuit_ref="monza", session="R", driver_ref=d,
                     team_ref=t, position=None if retired else i + 1, grid=i + 1,
                     status="Engine" if retired else "Finished")
            )  # fmt: skip
            rows.append(
                dict(season=2021, round=rnd, circuit_ref="monza", session="Q", driver_ref=d,
                     team_ref=t, position=i + 1, grid=None, status="")
            )  # fmt: skip
    pq.write_table(pa.Table.from_pylist(rows), path, compression="zstd")
    return path


def test_parse_seasons() -> None:
    assert parse_seasons("2014-2016") == [2014, 2015, 2016]
    assert parse_seasons("2019") == [2019]


def test_load_fixture_builds_seasons_with_dnf_reasons(tmp_path: Path) -> None:
    (season,) = load_fixture(tiny_fixture(tmp_path / "f.parquet"), [2021])
    assert [r.round for r in season.races] == [1, 2]
    second = season.races[1]
    assert second.circuit_ref == "monza" and len(second.qualifying) == 3
    c = next(e for e in second.race if e.driver_ref == "c")
    assert (c.position, c.dnf_reason) == (None, "mechanical")
    assert load_fixture(tmp_path / "f.parquet", [2019]) == []


def test_committed_fixture_is_small_and_covers_2014_2026() -> None:
    assert FIXTURE.stat().st_size < 5 * 1024 * 1024
    seasons = load_fixture(FIXTURE, parse_seasons("2014-2026"))
    assert [s.season for s in seasons] == list(range(2014, 2027))
    assert all(len(s.races) >= 17 for s in seasons)
    # Without positions the model would be scored on an alphabetical grid.
    assert all(e.position for s in seasons for r in s.races for e in r.qualifying)


def test_committed_baseline_passes_its_own_gate() -> None:
    """CI's gate: the current model on the fixture must not regress against the baseline."""
    baseline = Baseline.from_json(json.loads(BASELINE.read_text()))
    assert set(baseline.groups) == {"normal", "reset"}
    report = walk_forward(load_fixture(FIXTURE, parse_seasons("2014-2026")), default_model, 2000)
    gate = check_gate(report.groups, baseline)
    assert gate.ok, gate.reasons


async def test_script_gate_fails_on_a_stricter_baseline(tmp_path: Path) -> None:
    fixture = tiny_fixture(tmp_path / "f.parquet")
    base = tmp_path / "b.json"
    args = ["--seasons", "2021", "--n-sims", "200", "--fixture", str(fixture)]
    assert await run_backtest.main([*args, "--baseline", str(base), "--write-baseline"]) == 0
    md = tmp_path / "m.md"
    assert await run_backtest.main([*args, "--baseline", str(base), "--markdown", str(md)]) == 0
    assert "| normal |" in md.read_text()
    assert "| 2021 | 2 | 100% | 100% |" in md.read_text()  # "a" took pole and won both
    data = json.loads(base.read_text())
    data["groups"]["normal"]["brier_win"] *= 0.5
    base.write_text(json.dumps(data))
    assert await run_backtest.main([*args, "--baseline", str(base)]) == 1


async def test_store_report_writes_one_row_per_season(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    async with session_factory() as s:
        await s.execute(text("truncate backtest_results"))
        await s.commit()
    seasons = load_fixture(tiny_fixture(tmp_path / "f.parquet"), [2021])
    report = walk_forward(seasons, default_model, 200)
    assert await store_report(session_factory, report, "9.9.9") == 1
    async with session_factory() as s:
        row = (await s.execute(select(BacktestResult))).scalar_one()
        n = (await s.execute(select(func.count()).select_from(BacktestResult))).scalar_one()
    assert (row.season, row.model_version, row.n_races, n) == (2021, "9.9.9", 2, 1)
    assert row.brier_win == pytest.approx(report.seasons[0].metrics.brier_win)
