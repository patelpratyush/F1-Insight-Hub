"""GDPR export and the immediate half of account deletion (the worker purges the rest)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from f1_db.models import (
    AccountDeletion,
    FantasyPick,
    FantasyScore,
    FantasyTeam,
    Favorite,
    League,
    LeagueMember,
    NotificationOutbox,
    NotificationPrefs,
    PushSubscription,
)
from pydantic_core import to_json
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class AccountService:
    def __init__(self, session: AsyncSession, user_id: str) -> None:
        self.session, self.user_id = session, user_id

    async def _rows(self, query: Any) -> list[dict[str, Any]]:
        return [r._asdict() for r in await self.session.execute(query)]

    async def profile(self) -> dict[str, Any] | None:
        rows = await self._rows(
            text(
                'select id, name, email, "createdAt" as created_at from auth."user" where id = :u'
            ).bindparams(u=self.user_id)
        )
        return rows[0] if rows else None

    async def favorites(self) -> list[dict[str, Any]]:
        return await self._rows(
            select(Favorite.kind, Favorite.ref, Favorite.created_at)
            .where(Favorite.user_id == self.user_id)
            .order_by(Favorite.created_at)
        )

    async def notification_prefs(self) -> dict[str, Any] | None:
        p = NotificationPrefs
        rows = await self._rows(
            select(
                p.email_enabled,
                p.push_enabled,
                p.topics,
                p.timezone,
                p.quiet_start,
                p.quiet_end,
                p.urgent_override,
                p.updated_at,
            ).where(p.user_id == self.user_id)
        )
        return rows[0] if rows else None

    async def push_subscriptions(self) -> list[dict[str, Any]]:
        # Endpoints only: the keys are delivery secrets, not useful to the user.
        return await self._rows(
            select(PushSubscription.endpoint, PushSubscription.created_at)
            .where(PushSubscription.user_id == self.user_id)
            .order_by(PushSubscription.created_at)
        )

    async def fantasy_teams(self) -> list[dict[str, Any]]:
        teams = await self._rows(
            select(
                FantasyTeam.id,
                FantasyTeam.season_id,
                FantasyTeam.name,
                FantasyTeam.captain_ref,
                FantasyTeam.created_at,
            )
            .where(FantasyTeam.user_id == self.user_id)
            .order_by(FantasyTeam.created_at)
        )
        for team in teams:
            team["picks"] = await self._rows(
                select(FantasyPick.kind, FantasyPick.ref)
                .where(FantasyPick.team_id == team["id"])
                .order_by(FantasyPick.kind, FantasyPick.ref)
            )
        return teams

    async def league_memberships(self) -> list[dict[str, Any]]:
        # The caller's own membership only: never other members' ids or names.
        return await self._rows(
            select(
                League.id.label("league_id"),
                League.name.label("league_name"),
                League.season_id,
                (League.owner_user_id == self.user_id).label("is_owner"),
                LeagueMember.joined_at,
            )
            .join(LeagueMember, LeagueMember.league_id == League.id)
            .where(LeagueMember.user_id == self.user_id)
            .order_by(LeagueMember.joined_at)
        )

    async def fantasy_scores(self) -> list[dict[str, Any]]:
        return await self._rows(
            select(
                FantasyScore.team_id,
                FantasyScore.race_id,
                FantasyScore.rules_version,
                FantasyScore.total,
                FantasyScore.breakdown_json,
                FantasyScore.scored_at,
            )
            .join(FantasyTeam, FantasyTeam.id == FantasyScore.team_id)
            .where(FantasyTeam.user_id == self.user_id)
            .order_by(FantasyScore.scored_at)
        )

    async def mark_deleted(self) -> None:
        """One transaction: sign out everywhere, drop personal settings, record the request."""
        u = self.user_id
        # Sessions and credentials both go now, so nobody signs back in before the purge.
        for table in ("session", "account"):
            await self.session.execute(
                text(f'delete from auth."{table}" where "userId" = :u'),  # noqa: S608
                {"u": u},
            )
        for model in (PushSubscription, Favorite, NotificationPrefs):
            await self.session.execute(delete(model).where(model.user_id == u))
        await self.session.execute(
            delete(NotificationOutbox).where(
                NotificationOutbox.user_id == u, NotificationOutbox.status == "pending"
            )
        )
        await self.session.execute(
            insert(AccountDeletion).values(user_id=u).on_conflict_do_nothing()
        )
        await self.session.commit()


SECTIONS: list[tuple[str, Callable[[AccountService], Awaitable[Any]]]] = [
    ("profile", AccountService.profile),
    ("favorites", AccountService.favorites),
    ("notification_prefs", AccountService.notification_prefs),
    ("push_subscriptions", AccountService.push_subscriptions),
    ("fantasy_teams", AccountService.fantasy_teams),
    ("league_memberships", AccountService.league_memberships),
    ("fantasy_scores", AccountService.fantasy_scores),
]


async def export_json(
    session_factory: async_sessionmaker[AsyncSession], user_id: str
) -> AsyncIterator[bytes]:
    """One JSON object, streamed section by section. Owns its session: the request's
    dependency session may close before a streaming body finishes."""
    async with session_factory() as session:
        svc = AccountService(session, user_id)
        for i, (key, load) in enumerate(SECTIONS):
            yield (b"{" if i == 0 else b",") + to_json(key) + b":" + to_json(await load(svc))
    yield b"}"
