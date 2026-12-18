"""Seed a season's first prices and reprice the next round after each scored race."""

import uuid
from collections import defaultdict
from statistics import mean

from f1_core.fantasy.budget import Prices
from f1_core.fantasy.pricing import initial_prices, update_prices
from f1_core.fantasy.rules import ScoringRules
from f1_core.fantasy.scoring import score_constructor, score_driver
from f1_core.ids import uuid7
from f1_db.models import (
    ConstructorStanding,
    Driver,
    DriverStanding,
    FantasyPrice,
    Race,
    RaceSession,
    ScoringRule,
    Season,
    Team,
)
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from f1_worker.jobs.fantasy_scoring import Factory, load_results, rules_from_row

FORM_RACES = 3  # rolling window for recent points


async def _write(s: AsyncSession, season_id: uuid.UUID, rnd: int, prices: Prices) -> int:
    rows = [("driver", r, p) for r, p in prices.drivers.items()] + [
        ("constructor", r, p) for r, p in prices.constructors.items()
    ]
    written = 0
    for kind, ref, price in rows:
        res = await s.execute(
            insert(FantasyPrice)
            .values(id=uuid7(), season_id=season_id, round=rnd, ref=ref, kind=kind, price=price)
            .on_conflict_do_nothing(index_elements=["season_id", "round", "ref", "kind"])
        )
        written += getattr(res, "rowcount", 0) or 0
    await s.commit()
    return written


# This season's field: anyone with a result, a driver-team stint or a standings row in it.
# Before the first results, jobs/entry_list.py passes Jolpica's published entry list instead.
FIELD_SQL = """
select d.ref from drivers d where d.id in (
    select sr.driver_id from session_results sr join races r on r.id = sr.race_id
    where r.season_id = :sid
    union select st.driver_id from driver_team_stints st where st.season_id = :sid
    union select ds.driver_id from driver_standings ds where ds.season_id = :sid)
"""
TEAM_FIELD_SQL = """
select t.ref from teams t where t.id in (
    select sr.team_id from session_results sr join races r on r.id = sr.race_id
    where r.season_id = :sid
    union select st.team_id from driver_team_stints st where st.season_id = :sid
    union select cs.team_id from constructor_standings cs where cs.season_id = :sid)
"""


async def seed_initial_prices(
    session_factory: Factory, year: int, entry: tuple[list[str], list[str]] | None = None
) -> int:
    """Round 1 prices for a season with none yet. The field is this season's drivers and
    constructors, or `entry` (driver refs, team refs) before any result exists; with `entry`,
    refs missing from an already priced season are added and existing prices stay. Strength
    is their latest standings points at or before `year`, and refs with no standings
    (rookies, new teams) get the field median. shortcut: points stand in for Phase 3
    rating mu; switch to ratings once Phase 3 lands."""
    async with session_factory() as s:
        season_id = (
            await s.execute(select(Season.id).where(Season.year == year))
        ).scalar_one_or_none()
        if season_id is None:
            return 0
        if (
            entry is None
            and (
                await s.execute(select(FantasyPrice.id).where(FantasyPrice.season_id == season_id))
            ).first()
        ):
            return 0
        field = list((await s.execute(text(FIELD_SQL), {"sid": season_id})).scalars())
        team_field = list((await s.execute(text(TEAM_FIELD_SQL), {"sid": season_id})).scalars())
        if entry is not None:
            if field or team_field:
                return 0  # under way: results define the field, the list adds practice drivers
            field, team_field = entry
        if not field or not team_field:
            return 0
        drivers = {
            ref: float(pts)
            for ref, pts in await s.execute(
                select(Driver.ref, DriverStanding.points)
                .join(Driver, Driver.id == DriverStanding.driver_id)
                .join(Season, Season.id == DriverStanding.season_id)
                .where(Season.year <= year, Driver.ref.in_(field))
                .ext(distinct_on(Driver.ref))
                .order_by(Driver.ref, Season.year.desc(), DriverStanding.round.desc())
            )
        }
        teams = {
            ref: float(pts)
            for ref, pts in await s.execute(
                select(Team.ref, ConstructorStanding.points)
                .join(Team, Team.id == ConstructorStanding.team_id)
                .join(Season, Season.id == ConstructorStanding.season_id)
                .where(Season.year <= year, Team.ref.in_(team_field))
                .ext(distinct_on(Team.ref))
                .order_by(Team.ref, Season.year.desc(), ConstructorStanding.round.desc())
            )
        }
        prices = initial_prices({**drivers, **teams}, field, team_field)
        return await _write(s, season_id, 1, prices)


async def update_round_prices(session_factory: Factory, race_id: uuid.UUID) -> int:
    """Prices for the round after `race_id`, moved towards each ref's recent form."""
    async with session_factory() as s:
        race = (await s.execute(select(Race.round, Race.season_id).where(Race.id == race_id))).one()
        base = (
            await s.execute(
                select(FantasyPrice.kind, FantasyPrice.ref, FantasyPrice.price)
                .where(FantasyPrice.season_id == race.season_id, FantasyPrice.round <= race.round)
                .ext(distinct_on(FantasyPrice.kind, FantasyPrice.ref))
                .order_by(FantasyPrice.kind, FantasyPrice.ref, FantasyPrice.round.desc())
            )
        ).all()
        if not base:
            return 0
        rule = (
            await s.execute(select(ScoringRule).where(ScoringRule.active.is_(True)))
        ).scalar_one_or_none()
        rules = rules_from_row(rule) if rule else ScoringRules(version=1)
        recent = (
            await s.execute(
                select(Race.id)
                .join(RaceSession, (RaceSession.race_id == Race.id) & (RaceSession.type == "R"))
                .where(
                    Race.season_id == race.season_id,
                    Race.round <= race.round,
                    RaceSession.status == "finished",
                )
                .order_by(Race.round.desc())
                .limit(FORM_RACES)
            )
        ).scalars()
        points: dict[str, list[int]] = defaultdict(list)
        for rid in recent:
            results = await load_results(s, rid)
            for r in results:
                points[r.driver_ref].append(score_driver(r, rules, False))
            for team in {r.team_ref for r in results}:
                points[team].append(score_constructor(team, results, rules))
        current = Prices(
            drivers={ref: p for kind, ref, p in base if kind == "driver"},
            constructors={ref: p for kind, ref, p in base if kind == "constructor"},
        )
        form = {ref: float(mean(v)) for ref, v in points.items()}
        return await _write(s, race.season_id, race.round + 1, update_prices(current, form, rules))
