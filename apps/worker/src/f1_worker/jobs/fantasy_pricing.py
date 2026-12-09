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
from sqlalchemy import select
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


async def seed_initial_prices(session_factory: Factory, year: int) -> int:
    """Round 1 prices for a season with none yet, from the latest standings points at or
    before `year`. shortcut: points stand in for Phase 3 rating mu; drivers with no standings
    (rookies) get no price until they score, so switch to ratings once Phase 3 lands."""
    async with session_factory() as s:
        season_id = (
            await s.execute(select(Season.id).where(Season.year == year))
        ).scalar_one_or_none()
        if season_id is None:
            return 0
        if (
            await s.execute(select(FantasyPrice.id).where(FantasyPrice.season_id == season_id))
        ).first():
            return 0
        source = (
            await s.execute(
                select(DriverStanding.season_id)
                .join(Season, Season.id == DriverStanding.season_id)
                .where(Season.year <= year)
                .order_by(Season.year.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if source is None:
            return 0
        drivers = {
            ref: float(pts)
            for ref, pts in await s.execute(
                select(Driver.ref, DriverStanding.points)
                .join(Driver, Driver.id == DriverStanding.driver_id)
                .where(DriverStanding.season_id == source)
                .ext(distinct_on(Driver.ref))
                .order_by(Driver.ref, DriverStanding.round.desc())
            )
        }
        teams = {
            ref: float(pts)
            for ref, pts in await s.execute(
                select(Team.ref, ConstructorStanding.points)
                .join(Team, Team.id == ConstructorStanding.team_id)
                .where(ConstructorStanding.season_id == source)
                .ext(distinct_on(Team.ref))
                .order_by(Team.ref, ConstructorStanding.round.desc())
            )
        }
        return await _write(s, season_id, 1, initial_prices({**drivers, **teams}, drivers, teams))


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
