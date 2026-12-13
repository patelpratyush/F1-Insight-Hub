"""A whole fantasy weekend, end to end, against hand-computed totals (phase exit criterion)."""

import importlib.util
from pathlib import Path
from types import ModuleType

from f1_db.models import FantasyScore, FantasyTeam
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mock_weekend.py"

# Driver weekend points with rules v1 (quali + sprint + race):
#   d1 10+7+25 = 42      d2 9+8+(15-1) = 31        d3 8+6+(18+1+5 fastest lap) = 38
#   d4 7+5-10 DNF = 2    d5 6+4+0 DNS = 10         d6 5+3+(12+2) = 22
#   d7 4+2+(10+2) = 18   d8 DSQ = 0
# Constructors: t1 42+31+5 bonus = 78, t2 38+2 = 40 (DNF), t3 10+22 = 32 (DNS), t4 18+0 = 18.
# Alpha: d1(C) 84 + 31 + 38 + 22 + 18 + t1 78 + t3 32 = 303
# Bravo: d5(C, DNS) 20 + 38 + 2 + 22 + 0 + t2 40 + t4 18 = 140
# Charlie: d4(C, DNF) 4 + 31 + 10 + 18 + 0 + t1 78 + t2 40 = 181
EXPECTED = {"Alpha": 303, "Charlie": 181, "Bravo": 140}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mock_weekend", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_mock_weekend_totals_equal_hand_computed(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        await s.execute(text("delete from scoring_rules where version <> 1"))
        await s.execute(text("update scoring_rules set active = true where version = 1"))
        await s.commit()
    board = await _load().run(session_factory)
    assert board == [(1, "Alpha", 303), (2, "Charlie", 181), (3, "Bravo", 140)]
    async with session_factory() as s:
        rows = (await s.execute(select(FantasyTeam.name, FantasyScore).join(FantasyScore))).all()
    by_team = {name: score for name, score in rows}
    assert {n: sc.total for n, sc in by_team.items()} == EXPECTED
    assert by_team["Alpha"].breakdown_json["mw_d1"] == 84  # captain doubled
    assert by_team["Bravo"].breakdown_json["mw_d5"] == 20  # DNS captain keeps quali + sprint
    assert by_team["Charlie"].breakdown_json["mw_d4"] == 4  # DNF captain
    assert by_team["Bravo"].breakdown_json["mw_d8"] == 0  # DSQ
    assert all(sc.rules_version == 1 for sc in by_team.values())
    # Running the weekend again changes nothing (idempotent jobs).
    assert await _load().run(session_factory) == board
