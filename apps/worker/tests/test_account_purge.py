"""Account purge: personal data goes, fantasy history stays under an anonymised label."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta

import pytest
from f1_db.models import (
    AccountDeletion,
    AdminAudit,
    FantasyScore,
    FantasyTeam,
    League,
    LeagueMember,
    NotificationOutbox,
    Race,
    Season,
)
from f1_worker.jobs.account_purge import ANON_TEAM_NAME, account_purge, purge_overdue
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
T0 = datetime(2025, 1, 1, tzinfo=UTC)
ME = "gone-user"


@pytest.fixture
async def sf(session_factory: Factory) -> AsyncIterator[Factory]:
    async with session_factory() as s:
        await s.execute(
            text(
                "truncate seasons, drivers, teams, admin_audit, account_deletions,"
                " notification_outbox cascade"
            )
        )
        # Better Auth owns these tables in production; tests create the columns we touch.
        await s.execute(
            text('create table if not exists auth."user" (id text primary key, email text)')
        )
        for table in ("session", "account"):
            await s.execute(
                text(f'create table if not exists auth."{table}" (id text, "userId" text)')
            )
        await s.execute(text('truncate auth."user", auth."session", auth."account"'))
        for uid in (ME, "keep-user"):
            await s.execute(
                text('insert into auth."user" (id, email) values (:u, :e)'),
                {"u": uid, "e": f"{uid}@mail.test"},
            )
            for table in ("session", "account"):
                await s.execute(
                    text(f'insert into auth."{table}" values (:i, :u)'),  # noqa: S608
                    {"i": f"{table}-{uid}", "u": uid},
                )
        await s.commit()
    yield session_factory


async def seed_season(sf: Factory) -> tuple[uuid.UUID, uuid.UUID]:
    async with sf() as s:
        season = Season(year=1996)
        s.add(season)
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(1996, 3, 1)
        )
        s.add(race)
        await s.commit()
        return season.id, race.id


async def add_team(
    sf: Factory, season_id: uuid.UUID, race_id: uuid.UUID, uid: str, pts: int
) -> uuid.UUID:
    async with sf() as s:
        team = FantasyTeam(user_id=uid, season_id=season_id, name=f"{uid} racing", captain_ref="x")
        s.add(team)
        await s.flush()
        s.add(
            FantasyScore(
                team_id=team.id, race_id=race_id, rules_version=1, total=pts, breakdown_json={}
            )
        )
        await s.commit()
        return team.id


async def add_league(
    sf: Factory, season_id: uuid.UUID, owner: str, members: list[tuple[str, int]], code: str
) -> uuid.UUID:
    """members: (user_id, minutes after T0 they joined); the owner joins at T0."""
    async with sf() as s:
        league = League(
            name=f"L-{code}", owner_user_id=owner, invite_code=code, season_id=season_id
        )
        s.add(league)
        await s.flush()
        s.add(LeagueMember(league_id=league.id, user_id=owner, joined_at=T0))
        for uid, minutes in members:
            s.add(
                LeagueMember(
                    league_id=league.id, user_id=uid, joined_at=T0 + timedelta(minutes=minutes)
                )
            )
        await s.commit()
        return league.id


async def mark(sf: Factory, uid: str = ME, age: timedelta = timedelta(0)) -> None:
    async with sf() as s:
        s.add(AccountDeletion(user_id=uid, requested_at=datetime.now(UTC) - age))
        await s.commit()


async def test_purge_anonymises_history_and_settles_leagues(sf: Factory) -> None:
    season_id, race_id = await seed_season(sf)
    my_team = await add_team(sf, season_id, race_id, ME, 30)
    await add_team(sf, season_id, race_id, "keep-user", 10)
    # An earlier-joined former player is skipped: a placeholder never becomes owner.
    transferred = await add_league(
        sf, season_id, ME, [("late", 20), ("deleted:old", 1), ("early", 5)], "OWNED001"
    )
    alone = await add_league(sf, season_id, ME, [("deleted:old", 1)], "OWNED002")
    joined = await add_league(sf, season_id, "keep-user", [(ME, 1)], "JOINED01")
    async with sf() as s:
        s.add(
            NotificationOutbox(
                user_id=ME, event_id="e", channel="email", payload_json={}, status="sent"
            )
        )
        await s.commit()
    await mark(sf)

    result = await account_purge(sf, ME)
    assert result.purged
    assert (result.leagues_transferred, result.leagues_deleted, result.teams_anonymised) == (
        1,
        1,
        1,
    )

    async with sf() as s:
        team = await s.get(FantasyTeam, my_team)
        assert team is not None
        assert team.name == ANON_TEAM_NAME
        assert team.user_id != ME
        # The season leaderboard reads every team with its scores: the history still counts.
        board = (
            await s.execute(
                select(FantasyTeam.name, func.sum(FantasyScore.total))
                .join(FantasyScore, FantasyScore.team_id == FantasyTeam.id)
                .where(FantasyTeam.season_id == season_id)
                .group_by(FantasyTeam.name)
                .order_by(func.sum(FantasyScore.total).desc())
            )
        ).all()
        assert [tuple(r) for r in board] == [(ANON_TEAM_NAME, 30), ("keep-user racing", 10)]
        owned = await s.get(League, transferred)
        assert owned is not None and owned.owner_user_id == "early"
        assert await s.get(League, alone) is None
        assert await s.get(League, joined) is not None
        assert (await s.scalar(select(func.count()).where(LeagueMember.user_id == ME))) == 0
        # Memberships move to the team's placeholder: the league board still has the history.
        members = set(
            (
                await s.execute(
                    select(LeagueMember.user_id).where(LeagueMember.league_id == joined)
                )
            ).scalars()
        )
        assert members == {"keep-user", team.user_id}
        league_board = (
            await s.execute(
                select(FantasyTeam.name)
                .where(FantasyTeam.season_id == season_id, FantasyTeam.user_id.in_(members))
                .order_by(FantasyTeam.name)
            )
        ).scalars()
        assert list(league_board) == [ANON_TEAM_NAME, "keep-user racing"]
        assert (await s.scalar(select(func.count()).where(NotificationOutbox.user_id == ME))) == 0
        for table, col in (("user", "id"), ("session", '"userId"'), ("account", '"userId"')):
            mine = f'select count(*) from auth."{table}" where {col} = :u'  # noqa: S608
            assert (await s.execute(text(mine), {"u": ME})).scalar_one() == 0
            assert (await s.execute(text(mine), {"u": "keep-user"})).scalar_one() == 1
        marker = await s.get(AccountDeletion, ME)
        assert marker is not None and marker.purged_at is not None
        audits = list((await s.execute(select(AdminAudit))).scalars())
    assert len(audits) == 1
    audit = audits[0]
    assert audit.action == "account.purge"
    record = f"{audit.actor_user_id} {audit.payload}"
    for personal in (ME, f"{ME}@mail.test", "racing"):
        assert personal not in record


async def test_purge_twice_is_a_no_op(sf: Factory) -> None:
    season_id, race_id = await seed_season(sf)
    await add_team(sf, season_id, race_id, ME, 30)
    await mark(sf)
    assert (await account_purge(sf, ME)).purged
    again = await account_purge(sf, ME)
    assert not again.purged
    async with sf() as s:
        assert await s.scalar(select(func.count()).select_from(AdminAudit)) == 1
        assert (await s.scalar(select(func.count()).where(FantasyTeam.name == ANON_TEAM_NAME))) == 1


async def test_purge_without_a_deletion_request_does_nothing(sf: Factory) -> None:
    assert not (await account_purge(sf, ME)).purged
    async with sf() as s:
        mine = 'select count(*) from auth."user" where id = :u'
        assert (await s.execute(text(mine), {"u": ME})).scalar_one() == 1


async def test_safety_net_purges_only_requests_older_than_a_day(sf: Factory) -> None:
    await mark(sf, ME, timedelta(days=2))
    await mark(sf, "keep-user", timedelta(hours=1))
    assert await purge_overdue(sf) == 1
    async with sf() as s:
        old = await s.get(AccountDeletion, ME)
        new = await s.get(AccountDeletion, "keep-user")
        assert old is not None and old.purged_at is not None
        assert new is not None and new.purged_at is None
