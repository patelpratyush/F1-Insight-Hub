"""Freeze picks when a round locks, then score finished races idempotently."""

import uuid
from datetime import UTC, datetime
from typing import Any

import structlog
from f1_core.fantasy.rules import ScoringRules, TeamPicks
from f1_core.fantasy.scoring import DriverRaceResult, Status, score_team
from f1_core.ids import uuid7
from f1_db.models import (
    Driver,
    FantasyPickHistory,
    FantasyScore,
    FantasyTeam,
    LapRecord,
    Race,
    RaceSession,
    ScoringRule,
    SessionResult,
    Team,
)
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

log = structlog.get_logger()
Factory = async_sessionmaker[AsyncSession]


def map_status(status: str | None) -> Status:
    """Jolpica result status to the scoring status."""
    if status is None or status in ("Finished", "Lapped") or status.startswith("+"):
        return "finished"
    if status == "Did not start":
        return "dns"
    if status == "Disqualified":
        return "dsq"
    return "dnf"


async def load_results(s: AsyncSession, race_id: uuid.UUID) -> list[DriverRaceResult]:
    """One entry per race starter list (R results), with qualifying and sprint positions and
    the fastest lap from lap data when it exists."""
    rows = (
        await s.execute(
            select(SessionResult.session_type, Driver.ref, Team.ref, SessionResult)
            .join(Driver, Driver.id == SessionResult.driver_id)
            .join(Team, Team.id == SessionResult.team_id)
            .where(
                SessionResult.race_id == race_id,
                SessionResult.session_type.in_(("R", "Q", "SPRINT")),
            )
        )
    ).all()
    quali = {d: r.position for typ, d, _, r in rows if typ == "Q"}
    sprint = {d: r.position for typ, d, _, r in rows if typ == "SPRINT"}
    fastest = (
        await s.execute(
            select(Driver.ref)
            .join(LapRecord, LapRecord.driver_id == Driver.id)
            .join(RaceSession, RaceSession.id == LapRecord.race_session_id)
            .where(
                RaceSession.race_id == race_id,
                RaceSession.type == "R",
                LapRecord.lap_time_ms.is_not(None),
            )
            .order_by(LapRecord.lap_time_ms, LapRecord.lap_number)
            .limit(1)
        )
    ).scalar_one_or_none()
    return [
        DriverRaceResult(
            driver_ref=d,
            team_ref=t,
            grid=r.grid or None,  # Jolpica grid 0 = pit-lane start
            position=r.position,
            status=map_status(r.status),
            fastest_lap=d == fastest,
            quali_position=quali.get(d),
            sprint_position=sprint.get(d),
        )
        for typ, d, t, r in rows
        if typ == "R"
    ]


def rules_from_row(row: ScoringRule) -> ScoringRules:
    fields: dict[str, Any] = {
        k: tuple(v) if isinstance(v, list) else v for k, v in row.rules_json.items()
    }
    return ScoringRules(version=row.version, **fields)


async def snapshot_picks_at_lock(session_factory: Factory, race_id: uuid.UUID) -> int:
    """Copies every team's current picks for the race's round. Idempotent per (team, round)."""
    async with session_factory() as s:
        result = await s.execute(
            text(
                """
                insert into fantasy_pick_history (id, team_id, round, snapshot_json)
                select gen_random_uuid(), t.id, r.round, jsonb_build_object(
                    'name', t.name,
                    'captain_ref', t.captain_ref,
                    'driver_refs', (select jsonb_agg(p.ref order by p.ref) from fantasy_picks p
                                    where p.team_id = t.id and p.kind = 'driver'),
                    'constructor_refs', (select jsonb_agg(p.ref order by p.ref) from fantasy_picks p
                                         where p.team_id = t.id and p.kind = 'constructor'))
                from races r join fantasy_teams t on t.season_id = r.season_id
                where r.id = :race_id
                  and exists (select 1 from fantasy_picks p where p.team_id = t.id)
                on conflict (team_id, round) do nothing
                """
            ),
            {"race_id": race_id},
        )
        await s.commit()
    n: int = getattr(result, "rowcount", 0) or 0
    log.info("fantasy_snapshot", race_id=str(race_id), teams=n)
    return n


async def score_race(
    session_factory: Factory, race_id: uuid.UUID, rules_version: int | None = None
) -> int:
    """Scores every team that has a lock snapshot for the race's round with the given (or
    active) rules version. Returns rows written; re-runs and concurrent runs write nothing new."""
    async with session_factory() as s:
        # Serialise scoring of one race; ON CONFLICT below makes re-runs no-ops anyway.
        await s.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(race_id), 0))))
        race = (
            await s.execute(
                select(Race.round, Race.season_id, RaceSession.status)
                .join(RaceSession, (RaceSession.race_id == Race.id) & (RaceSession.type == "R"))
                .where(Race.id == race_id)
            )
        ).one_or_none()
        if race is None or race.status == "cancelled":
            return 0
        rule_q = select(ScoringRule)
        rule_q = rule_q.where(
            ScoringRule.version == rules_version
            if rules_version is not None
            else ScoringRule.active.is_(True)
        )
        rule = (await s.execute(rule_q)).scalar_one_or_none()
        results = await load_results(s, race_id)
        if rule is None or not results:
            return 0
        rules = rules_from_row(rule)
        snapshots = (
            await s.execute(
                select(FantasyPickHistory)
                .join(FantasyTeam, FantasyTeam.id == FantasyPickHistory.team_id)
                .where(
                    FantasyTeam.season_id == race.season_id,
                    FantasyPickHistory.round == race.round,
                )
            )
        ).scalars()
        written = 0
        for snap in snapshots:
            j: dict[str, Any] = snap.snapshot_json
            picks = TeamPicks(
                tuple(j["driver_refs"] or ()), tuple(j["constructor_refs"] or ()), j["captain_ref"]
            )
            b = score_team(picks, results, rules)
            res = await s.execute(
                insert(FantasyScore)
                .values(
                    id=uuid7(),
                    team_id=snap.team_id,
                    race_id=race_id,
                    rules_version=rules.version,
                    total=b.total,
                    breakdown_json=b.by_pick,
                )
                .on_conflict_do_nothing(index_elements=["team_id", "race_id", "rules_version"])
            )
            written += getattr(res, "rowcount", 0) or 0
        await s.commit()
    log.info("fantasy_scored", race_id=str(race_id), version=rules.version, rows=written)
    return written


async def tick_fantasy(ctx: dict[str, Any]) -> int:
    """Every 5 minutes: snapshot rounds whose lock has passed while the race is still to
    finish; score finished races not yet scored with the active rules, then reprice."""
    from f1_worker.jobs.fantasy_pricing import seed_initial_prices, update_round_prices

    f: Factory = ctx["session_factory"]
    done = await seed_initial_prices(f, datetime.now(UTC).year)
    async with f() as s:
        to_snapshot = (
            (
                await s.execute(
                    text(
                        """
                    select r.id from races r
                    join race_sessions rs on rs.race_id = r.id and rs.type = 'R'
                    left join race_sessions q on q.race_id = r.id and q.type = 'Q'
                    where coalesce(q.starts_at, rs.starts_at) <= now()
                      and rs.status not in ('finished', 'cancelled')
                      and exists (select 1 from fantasy_teams t where t.season_id = r.season_id)
                    """
                    )
                )
            )
            .scalars()
            .all()
        )
        to_score = (
            (
                await s.execute(
                    text(
                        """
                    select r.id from races r
                    join race_sessions rs on rs.race_id = r.id and rs.type = 'R'
                    where rs.status = 'finished'
                      and exists (select 1 from session_results sr
                                  where sr.race_id = r.id and sr.session_type = 'R')
                      and exists (select 1 from fantasy_pick_history h
                                  join fantasy_teams t on t.id = h.team_id
                                  where t.season_id = r.season_id and h.round = r.round)
                      and not exists (select 1 from fantasy_scores fs
                                      join scoring_rules sr2 on sr2.version = fs.rules_version
                                      where fs.race_id = r.id and sr2.active)
                    order by r.race_date
                    """
                    )
                )
            )
            .scalars()
            .all()
        )
    for race_id in to_snapshot:
        done += await snapshot_picks_at_lock(f, race_id)
    for race_id in to_score:
        done += await score_race(f, race_id)
        done += await update_round_prices(f, race_id)
    return done
