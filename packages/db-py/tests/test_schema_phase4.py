from dataclasses import asdict
from datetime import date

import pytest
from f1_core.fantasy.rules import ScoringRules
from f1_db.models import (
    FantasyPick,
    FantasyPrice,
    FantasyScore,
    FantasyTeam,
    Race,
    ScoringRule,
    Season,
)
from f1_db.session import make_session_factory
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession


async def test_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names >= {
        "scoring_rules",
        "fantasy_prices",
        "fantasy_teams",
        "fantasy_picks",
        "fantasy_pick_history",
        "fantasy_scores",
    }


async def test_rules_v1_seeded_active_and_only_one_active(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        v1 = (await s.execute(select(ScoringRule).where(ScoringRule.version == 1))).scalar_one()
        assert v1.active
        defaults = {
            k: list(v) if isinstance(v, tuple) else v for k, v in asdict(ScoringRules(1)).items()
        }
        assert v1.rules_json == {k: v for k, v in defaults.items() if k != "version"}
        s.add(ScoringRule(version=9001, rules_json={}, active=True))
        with pytest.raises(IntegrityError):
            await s.commit()


async def _season(s: AsyncSession, year: int) -> Season:
    season = Season(year=year)
    s.add(season)
    await s.flush()
    return season


async def test_one_team_per_user_season_and_unique_picks(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        season = await _season(s, 2094)
        team = FantasyTeam(user_id="u1", season_id=season.id, name="Team", captain_ref="a")
        s.add(team)
        await s.commit()
        await s.refresh(team)
        assert team.created_at is not None
        team_id = team.id
        s.add(FantasyTeam(user_id="u1", season_id=season.id, name="Again", captain_ref="a"))
        with pytest.raises(IntegrityError):
            await s.commit()
        await s.rollback()
        s.add(FantasyPick(team_id=team_id, ref="a", kind="driver"))
        await s.commit()
        s.add(FantasyPick(team_id=team_id, ref="a", kind="driver"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_kind_is_checked(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        season = await _season(s, 2093)
        s.add(FantasyPrice(season_id=season.id, round=1, ref="a", kind="pilot", price=100))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_scores_unique_per_team_race_version(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        season = await _season(s, 2092)
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(2092, 3, 1)
        )
        team = FantasyTeam(user_id="u2", season_id=season.id, name="Team", captain_ref="a")
        s.add_all([race, team])
        await s.flush()
        row = dict(team_id=team.id, race_id=race.id, total=10, breakdown_json={"a": 10})
        s.add_all([FantasyScore(rules_version=1, **row), FantasyScore(rules_version=2, **row)])
        await s.commit()
        s.add(FantasyScore(rules_version=1, **row))
        with pytest.raises(IntegrityError):
            await s.commit()
