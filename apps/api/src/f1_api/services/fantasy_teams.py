import uuid
from dataclasses import dataclass
from datetime import datetime

from f1_core.fantasy.budget import Prices, TeamError, validate_team
from f1_core.fantasy.rules import BUDGET, TeamPicks
from f1_core.ids import uuid7
from f1_db.models import (
    Driver,
    FantasyPick,
    FantasyPrice,
    FantasyTeam,
    Race,
    RaceSession,
    Season,
    Team,
)
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from f1_api.errors import ProblemError
from f1_api.schemas.fantasy_teams import FantasyTeamState, PriceOut, PricesOut, TeamIn, TeamOut


@dataclass(frozen=True)
class RoundLock:
    race_id: uuid.UUID
    round: int
    locks_at: datetime
    locked: bool


async def current_round(session: AsyncSession, season_id: uuid.UUID) -> RoundLock | None:
    """The first round whose race has not finished. It locks at qualifying start (race start
    if no qualifying session is known), judged by the database clock, never Python's."""
    q, r = aliased(RaceSession), aliased(RaceSession)
    locks_at = func.coalesce(q.starts_at, r.starts_at)
    row = (
        await session.execute(
            select(Race.id, Race.round, locks_at, func.clock_timestamp() >= locks_at)
            .join(r, (r.race_id == Race.id) & (r.type == "R"))
            .outerjoin(q, (q.race_id == Race.id) & (q.type == "Q"))
            .where(Race.season_id == season_id, r.status.not_in(("finished", "cancelled")))
            .order_by(Race.round)
            .limit(1)
        )
    ).one_or_none()
    return RoundLock(*row) if row else None


class FantasyTeamService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _season_id(self, year: int) -> uuid.UUID:
        sid = (
            await self.session.execute(select(Season.id).where(Season.year == year))
        ).scalar_one_or_none()
        if sid is None:
            raise ProblemError(404, "Not found", f"No season {year}")
        return sid

    async def _prices(self, season_id: uuid.UUID, rnd: int | None) -> tuple[Prices, PricesOut]:
        """Each ref's latest price set at or before `rnd` (any round when `rnd` is None)."""
        stmt = (
            select(FantasyPrice.kind, FantasyPrice.ref, FantasyPrice.price)
            .where(FantasyPrice.season_id == season_id)
            .ext(distinct_on(FantasyPrice.kind, FantasyPrice.ref))
            .order_by(FantasyPrice.kind, FantasyPrice.ref, FantasyPrice.round.desc())
        )
        if rnd is not None:
            stmt = stmt.where(FantasyPrice.round <= rnd)
        rows = (await self.session.execute(stmt)).all()
        drivers = {ref: p for kind, ref, p in rows if kind == "driver"}
        teams = {ref: p for kind, ref, p in rows if kind == "constructor"}
        driver_names = {
            ref: f"{given} {family}"
            for ref, given, family in await self.session.execute(
                select(Driver.ref, Driver.given_name, Driver.family_name).where(
                    Driver.ref.in_(drivers)
                )
            )
        }
        team_names = {
            ref: name
            for ref, name in await self.session.execute(
                select(Team.ref, Team.name).where(Team.ref.in_(teams))
            )
        }
        year = (
            await self.session.execute(select(Season.year).where(Season.id == season_id))
        ).scalar_one()
        out = PricesOut(
            season=year,
            round=rnd,
            drivers=[
                PriceOut(ref=r, name=driver_names.get(r, r), price=p) for r, p in drivers.items()
            ],
            constructors=[
                PriceOut(ref=r, name=team_names.get(r, r), price=p) for r, p in teams.items()
            ],
        )
        return Prices(drivers=drivers, constructors=teams), out

    async def prices(self, year: int, rnd: int | None) -> PricesOut:
        season_id = await self._season_id(year)
        if rnd is None:
            lock = await current_round(self.session, season_id)
            rnd = lock.round if lock else None
        return (await self._prices(season_id, rnd))[1]

    async def _team(self, user_id: str, season_id: uuid.UUID, prices: Prices) -> TeamOut | None:
        team = (
            await self.session.execute(
                select(FantasyTeam).where(
                    FantasyTeam.user_id == user_id, FantasyTeam.season_id == season_id
                )
            )
        ).scalar_one_or_none()
        if team is None:
            return None
        picks = (
            await self.session.execute(
                select(FantasyPick.kind, FantasyPick.ref)
                .where(FantasyPick.team_id == team.id)
                .order_by(FantasyPick.ref)
            )
        ).all()
        picked = TeamPicks(
            driver_refs=tuple(ref for kind, ref in picks if kind == "driver"),
            constructor_refs=tuple(ref for kind, ref in picks if kind == "constructor"),
            captain_ref=team.captain_ref,
        )
        try:
            cost: int | None = prices.cost(picked)
        except KeyError:
            cost = None
        return TeamOut(
            name=team.name,
            driver_refs=list(picked.driver_refs),
            constructor_refs=list(picked.constructor_refs),
            captain_ref=team.captain_ref,
            cost=cost,
        )

    async def state(self, user_id: str, year: int) -> FantasyTeamState:
        season_id = await self._season_id(year)
        lock = await current_round(self.session, season_id)
        prices, prices_out = await self._prices(season_id, lock.round if lock else None)
        return FantasyTeamState(
            season=year,
            round=lock.round if lock else None,
            locks_at=lock.locks_at if lock else None,
            locked=lock.locked if lock else False,
            budget=BUDGET,
            team=await self._team(user_id, season_id, prices),
            prices=prices_out,
        )

    async def save(self, user_id: str, body: TeamIn) -> FantasyTeamState:
        season_id = await self._season_id(body.season)
        # The upsert row-locks the team, so concurrent saves by one user run one at a time;
        # the lock check below then reads the clock after any wait. Errors roll back.
        team_id = (
            await self.session.execute(
                insert(FantasyTeam)
                .values(
                    id=uuid7(),
                    user_id=user_id,
                    season_id=season_id,
                    name=body.name,
                    captain_ref=body.captain_ref,
                )
                .on_conflict_do_update(
                    index_elements=["user_id", "season_id"],
                    set_={"name": body.name, "captain_ref": body.captain_ref},
                )
                .returning(FantasyTeam.id)
            )
        ).scalar_one()
        lock = await current_round(self.session, season_id)
        if lock and lock.locked:
            raise ProblemError(
                409,
                "Team locked",
                "Picks are locked for this round.",
                extra={"code": "LOCKED", "locks_at": lock.locks_at.isoformat()},
            )
        prices, _ = await self._prices(season_id, lock.round if lock else None)
        picks = TeamPicks(tuple(body.driver_refs), tuple(body.constructor_refs), body.captain_ref)
        try:
            validate_team(picks, prices)
        except TeamError as e:
            raise ProblemError(422, "Invalid team", e.message, extra={"code": e.code}) from e
        await self.session.execute(delete(FantasyPick).where(FantasyPick.team_id == team_id))
        self.session.add_all(
            [FantasyPick(team_id=team_id, ref=r, kind="driver") for r in picks.driver_refs]
            + [
                FantasyPick(team_id=team_id, ref=r, kind="constructor")
                for r in picks.constructor_refs
            ]
        )
        await self.session.commit()
        return await self.state(user_id, body.season)
