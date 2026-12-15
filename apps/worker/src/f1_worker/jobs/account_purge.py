"""GDPR purge after DELETE /v1/account: anonymise fantasy history, settle leagues, remove
the Better Auth user. Runs once per account_deletions row; reruns are no-ops."""

import uuid
from dataclasses import dataclass
from datetime import timedelta

import structlog
from f1_db.base import utcnow
from f1_db.models import (
    AccountDeletion,
    AdminAudit,
    FantasyTeam,
    Favorite,
    League,
    LeagueMember,
    NotificationOutbox,
    NotificationPrefs,
    PushSubscription,
)
from f1_db.models.account import DELETED_USER_PREFIX, FORMER_PLAYER
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

ANON_TEAM_NAME = FORMER_PLAYER
OVERDUE = timedelta(days=1)

log = structlog.get_logger()


@dataclass(frozen=True)
class PurgeResult:
    purged: bool
    teams_anonymised: int = 0
    leagues_transferred: int = 0
    leagues_deleted: int = 0
    memberships_anonymised: int = 0


async def account_purge(
    session_factory: async_sessionmaker[AsyncSession], user_id: str
) -> PurgeResult:
    async with session_factory() as s:
        marker = (
            await s.execute(
                select(AccountDeletion).where(AccountDeletion.user_id == user_id).with_for_update()
            )
        ).scalar_one_or_none()
        if marker is None or marker.purged_at is not None:
            return PurgeResult(purged=False)

        # fantasy_teams.user_id is NOT NULL (Phase 4 schema): a random placeholder per purge
        # unlinks teams and league memberships from the person, keeps (user_id, season_id)
        # unique, and keeps the history in league leaderboards.
        placeholder = f"{DELETED_USER_PREFIX}{uuid.uuid4().hex}"
        transferred = deleted = 0
        owned = (await s.execute(select(League).where(League.owner_user_id == user_id))).scalars()
        for league in list(owned):
            heir = (
                await s.execute(
                    select(LeagueMember.user_id)
                    .where(
                        LeagueMember.league_id == league.id,
                        LeagueMember.user_id != user_id,
                        # A former player can never own a league.
                        LeagueMember.user_id.not_like(f"{DELETED_USER_PREFIX}%"),
                    )
                    .order_by(LeagueMember.joined_at, LeagueMember.user_id)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if heir is None:
                await s.delete(league)
                deleted += 1
            else:
                league.owner_user_id = heir
                transferred += 1
        await s.flush()
        memberships = await s.execute(
            update(LeagueMember).where(LeagueMember.user_id == user_id).values(user_id=placeholder)
        )
        teams = await s.execute(
            update(FantasyTeam)
            .where(FantasyTeam.user_id == user_id)
            .values(user_id=placeholder, name=ANON_TEAM_NAME)
        )
        # The api already removed these; a token still valid then may have recreated some.
        for model in (Favorite, NotificationPrefs, PushSubscription, NotificationOutbox):
            await s.execute(delete(model).where(model.user_id == user_id))
        for table in ("session", "account"):
            await s.execute(
                text(f'delete from auth."{table}" where "userId" = :u'),  # noqa: S608
                {"u": user_id},
            )
        await s.execute(text('delete from auth."user" where id = :u'), {"u": user_id})

        result = PurgeResult(
            purged=True,
            teams_anonymised=getattr(teams, "rowcount", 0),
            leagues_transferred=transferred,
            leagues_deleted=deleted,
            memberships_anonymised=getattr(memberships, "rowcount", 0),
        )
        marker.purged_at = utcnow()
        # No personal data in the audit trail: not even the (pseudonymous) user id.
        s.add(
            AdminAudit(
                actor_user_id="system",
                action="account.purge",
                payload={
                    "teams_anonymised": result.teams_anonymised,
                    "leagues_transferred": result.leagues_transferred,
                    "leagues_deleted": result.leagues_deleted,
                    "memberships_anonymised": result.memberships_anonymised,
                },
            )
        )
        await s.commit()
    log.info("account_purged")
    return result


async def purge_overdue(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Safety net for purge jobs that were never enqueued (Redis down) or kept failing."""
    async with session_factory() as s:
        ids = list(
            (
                await s.execute(
                    select(AccountDeletion.user_id).where(
                        AccountDeletion.purged_at.is_(None),
                        AccountDeletion.requested_at < utcnow() - OVERDUE,
                    )
                )
            ).scalars()
        )
    return sum([(await account_purge(session_factory, uid)).purged for uid in ids])
