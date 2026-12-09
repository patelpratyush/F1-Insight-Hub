"""Backtest fixture loading and result storage."""

from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
from f1_core.backtest import BacktestReport, RaceData, SeasonData
from f1_core.ratings import Entry, dnf_reason
from f1_db.models import BacktestResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

FIXTURE = Path(__file__).resolve().parents[3] / "tests" / "data" / "backtest_2014_2025.parquet"


def parse_seasons(spec: str) -> list[int]:
    """'2014-2025' or '2019' -> list of seasons."""
    first, _, last = spec.partition("-")
    return list(range(int(first), int(last or first) + 1))


def load_fixture(path: Path, seasons: list[int]) -> list[SeasonData]:
    """Recorded Jolpica race + qualifying rows -> walk-forward input.
    shortcut: no historical weather is recorded, so every race has rain_probability 0."""
    rows = pq.read_table(path).to_pylist()
    races: dict[int, dict[int, dict[str, list[Entry]]]] = defaultdict(
        lambda: defaultdict(lambda: {"R": [], "Q": []})
    )
    circuits: dict[tuple[int, int], str] = {}
    for r in rows:
        if r["season"] not in seasons:
            continue
        reason = dnf_reason(r["status"]) if r["session"] == "R" and r["position"] is None else None
        races[r["season"]][r["round"]][r["session"]].append(
            Entry(r["driver_ref"], r["team_ref"], r["position"], r["grid"], reason)
        )
        circuits[(r["season"], r["round"])] = r["circuit_ref"]
    return [
        SeasonData(
            season,
            [
                RaceData(season, rnd, circuits[(season, rnd)], s["Q"], s["R"], 0.0)
                for rnd, s in sorted(by_round.items())
            ],
        )
        for season, by_round in sorted(races.items())
    ]


async def store_report(
    session_factory: async_sessionmaker[AsyncSession], report: BacktestReport, model_version: str
) -> int:
    async with session_factory() as s:
        s.add_all(
            BacktestResult(
                model_version=model_version,
                season=r.season,
                brier_win=r.metrics.brier_win,
                brier_podium=r.metrics.brier_podium,
                rank_corr=r.metrics.rank_corr,
                n_races=r.metrics.n_races,
            )
            for r in report.seasons
        )
        await s.commit()
    return len(report.seasons)
