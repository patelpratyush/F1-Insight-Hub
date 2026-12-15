import uuid

from f1_core.fantasy.invite import new_invite_code, normalise_invite_code
from f1_core.ids import uuid7
from f1_db.models import FantasyTeam, League, LeagueMember, Season
from f1_db.models.account import DELETED_USER_PREFIX, FORMER_PLAYER
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.errors import ProblemError
from f1_api.schemas.leagues import LeagueDetail, LeagueIn, LeagueMemberOut, LeagueOut

MAX_OWNED = 5


def _not_found() -> ProblemError:
    return ProblemError(404, "Not found", "No such league")


def _invite_not_found() -> ProblemError:
    # Same body for unknown, malformed and expired codes: nothing about leagues leaks.
    return ProblemError(404, "Invite not found")


class LeagueService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _member_count(self, league_id: uuid.UUID) -> int:
        """Members who take a seat: a deleted account's anonymised membership stays for the
        league leaderboard but cannot be removed (its id is hidden), so it does not count."""
        count: int = (
            await self.session.execute(
                select(func.count()).where(
                    LeagueMember.league_id == league_id,
                    LeagueMember.user_id.not_like(f"{DELETED_USER_PREFIX}%"),
                )
            )
        ).scalar_one()
        return count

    async def _out(self, league: League, user_id: str) -> LeagueOut:
        count = await self._member_count(league.id)
        year = (
            await self.session.execute(select(Season.year).where(Season.id == league.season_id))
        ).scalar_one()
        return LeagueOut(
            id=league.id,
            name=league.name,
            season=year,
            invite_code=league.invite_code if league.owner_user_id == user_id else None,
            is_owner=league.owner_user_id == user_id,
            member_count=count,
            max_members=league.max_members,
            created_at=league.created_at,
        )

    async def _member_league(self, user_id: str, league_id: uuid.UUID) -> League:
        league = (
            await self.session.execute(
                select(League)
                .join(LeagueMember, LeagueMember.league_id == League.id)
                .where(League.id == league_id, LeagueMember.user_id == user_id)
            )
        ).scalar_one_or_none()
        if league is None:
            raise _not_found()  # non-members cannot tell a league exists
        return league

    async def create(self, user_id: str, body: LeagueIn) -> LeagueOut:
        season_id = (
            await self.session.execute(select(Season.id).where(Season.year == body.season))
        ).scalar_one_or_none()
        if season_id is None:
            raise ProblemError(404, "Not found", f"No season {body.season}")
        # Serialise one user's creates so the ownership cap cannot be raced.
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(f"league-owner:{user_id}", 0)))
        )
        owned = (
            await self.session.execute(select(func.count()).where(League.owner_user_id == user_id))
        ).scalar_one()
        if owned >= MAX_OWNED:
            raise ProblemError(
                409,
                "Too many leagues",
                f"You can own at most {MAX_OWNED} leagues.",
                extra={"code": "TOO_MANY_LEAGUES"},
            )
        league_id = None
        while league_id is None:  # an invite code collision is ~1 in 10^12: just retry
            league_id = (
                await self.session.execute(
                    insert(League)
                    .values(
                        id=uuid7(),
                        name=body.name,
                        owner_user_id=user_id,
                        invite_code=new_invite_code(),
                        season_id=season_id,
                    )
                    .on_conflict_do_nothing(index_elements=["invite_code"])
                    .returning(League.id)
                )
            ).scalar_one_or_none()
        self.session.add(LeagueMember(league_id=league_id, user_id=user_id))
        await self.session.commit()
        league = await self.session.get(League, league_id)
        assert league is not None
        return await self._out(league, user_id)

    async def join(self, user_id: str, raw_code: str) -> LeagueOut:
        code = normalise_invite_code(raw_code)
        if code is None:
            raise _invite_not_found()
        # Row lock: concurrent joins see a consistent member count.
        league = (
            await self.session.execute(
                select(League).where(League.invite_code == code).with_for_update()
            )
        ).scalar_one_or_none()
        if league is None:
            raise _invite_not_found()
        member = await self.session.get(LeagueMember, (league.id, user_id))
        if member is None:
            if await self._member_count(league.id) >= league.max_members:
                raise ProblemError(
                    409, "League full", "This league is full.", extra={"code": "FULL"}
                )
            self.session.add(LeagueMember(league_id=league.id, user_id=user_id))
            await self.session.commit()
        return await self._out(league, user_id)

    async def mine(self, user_id: str) -> list[LeagueOut]:
        leagues = (
            await self.session.execute(
                select(League)
                .join(LeagueMember, LeagueMember.league_id == League.id)
                .where(LeagueMember.user_id == user_id)
                .order_by(League.created_at, League.id)
            )
        ).scalars()
        return [await self._out(lg, user_id) for lg in leagues]

    async def detail(self, user_id: str, league_id: uuid.UUID) -> LeagueDetail:
        league = await self._member_league(user_id, league_id)
        rows = (
            await self.session.execute(
                select(LeagueMember.user_id, LeagueMember.joined_at, FantasyTeam.name)
                .outerjoin(
                    FantasyTeam,
                    (FantasyTeam.user_id == LeagueMember.user_id)
                    & (FantasyTeam.season_id == league.season_id),
                )
                .where(LeagueMember.league_id == league.id)
                .order_by(LeagueMember.joined_at, LeagueMember.user_id)
            )
        ).all()
        members = [
            # A deleted account's membership: shown by label, never by its placeholder id.
            LeagueMemberOut(user_id=None, team_name=FORMER_PLAYER, is_owner=False, joined_at=at)
            if uid.startswith(DELETED_USER_PREFIX)
            else LeagueMemberOut(
                user_id=uid, team_name=team, is_owner=uid == league.owner_user_id, joined_at=at
            )
            for uid, at, team in rows
        ]
        out = await self._out(league, user_id)
        return LeagueDetail(**out.model_dump(), members=members)

    async def remove(self, user_id: str, league_id: uuid.UUID, target: str) -> None:
        league = await self._member_league(user_id, league_id)
        if target == league.owner_user_id:
            if user_id == target:
                raise ProblemError(
                    409,
                    "Owner cannot leave",
                    "Transfer or delete the league first.",
                    extra={"code": "OWNER_CANNOT_LEAVE"},
                )
            raise ProblemError(403, "Forbidden", "Only the owner can remove members.")
        if user_id not in (target, league.owner_user_id):
            raise ProblemError(403, "Forbidden", "Only the owner can remove members.")
        res = await self.session.execute(
            delete(LeagueMember).where(
                LeagueMember.league_id == league.id, LeagueMember.user_id == target
            )
        )
        if not getattr(res, "rowcount", 0):
            raise ProblemError(404, "Not found", "No such member")
        if user_id != target:  # owner removal: retire the code the removed member knows
            while True:  # a collision is ~1 in 10^12: retry
                try:
                    async with self.session.begin_nested():
                        await self.session.execute(
                            update(League)
                            .where(League.id == league.id)
                            .values(invite_code=new_invite_code())
                        )
                    break
                except IntegrityError:
                    continue
        await self.session.commit()
