import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from f1_core.fantasy.leaderboard import TeamTotals, rank, trends
from f1_db.models import FantasyScore, FantasyTeam, League, LeagueMember, Race, Season
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.errors import ProblemError
from f1_api.schemas.leaderboards import Leaderboard, LeaderboardEntry

log = logging.getLogger(__name__)
CACHE_SECONDS = 60


def display_name(name: str | None) -> str:
    # Some sign-up flows put the email in `name`; never show it.
    return name.strip() if name and name.strip() and "@" not in name else "Player"


class LeaderboardService:
    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self.session, self.redis = session, redis

    async def _rows(self, season_id: uuid.UUID, members: list[str] | None) -> list[dict[str, Any]]:
        """Ranked rows (with user_id, internal only) for the season or a set of users."""
        q = select(FantasyTeam).where(FantasyTeam.season_id == season_id)
        if members is not None:
            q = q.where(FantasyTeam.user_id.in_(members))
        teams = {str(t.id): t for t in (await self.session.execute(q)).scalars()}
        if not teams:
            return []
        # Per race, the newest rules version counts: an admin rescore supersedes, never edits.
        scores = await self.session.execute(
            select(FantasyScore.team_id, Race.round, FantasyScore.total)
            .join(Race, Race.id == FantasyScore.race_id)
            .where(FantasyScore.team_id.in_([t.id for t in teams.values()]))
            .ext(distinct_on(FantasyScore.team_id, FantasyScore.race_id))
            .order_by(FantasyScore.team_id, FantasyScore.race_id, FantasyScore.rules_version.desc())
        )
        per_race: dict[str, dict[int, int]] = {tid: {} for tid in teams}
        for team_id, rnd, total in scores:
            per_race[str(team_id)][rnd] = total
        names = {
            uid: name
            for uid, name in await self.session.execute(
                text('select id, name from auth."user" where id = any(:ids)'),
                {"ids": [t.user_id for t in teams.values()]},
            )
        }
        entries = [TeamTotals(tid, t.name, t.created_at, per_race[tid]) for tid, t in teams.items()]
        moves = trends(entries)
        last = max((r for pr in per_race.values() for r in pr), default=None)
        return [
            {
                "user_id": teams[r.team_id].user_id,
                "rank": r.rank,
                "team_name": r.name,
                "user_display": display_name(names.get(teams[r.team_id].user_id)),
                "total": r.total,
                "last_round": per_race[r.team_id].get(last) if last is not None else None,
                "trend": moves[r.team_id],
            }
            for r in rank(entries)
        ]

    async def _global(
        self, season_id: uuid.UUID, year: int
    ) -> tuple[list[dict[str, Any]], datetime]:
        key = f"lb:{year}"
        try:
            cached = await self.redis.get(key)
        except Exception:
            log.warning("leaderboard cache unavailable")
            cached = None
        if cached:
            data = json.loads(cached)
            return data["rows"], datetime.fromisoformat(data["updated_at"])
        rows, now = await self._rows(season_id, None), datetime.now(UTC)
        try:
            payload = json.dumps({"rows": rows, "updated_at": now.isoformat()})
            await self.redis.set(key, payload, ex=CACHE_SECONDS)
        except Exception:
            log.warning("leaderboard cache unavailable")
        return rows, now

    async def board(
        self, user_id: str, year: int, scope: str, page: int, page_size: int
    ) -> Leaderboard:
        season_id = (
            await self.session.execute(select(Season.id).where(Season.year == year))
        ).scalar_one_or_none()
        if season_id is None:
            raise ProblemError(404, "Not found", f"No season {year}")
        if scope == "global":
            rows, updated = await self._global(season_id, year)
        else:
            league_id = uuid.UUID(scope.removeprefix("league:"))
            league = (
                await self.session.execute(
                    select(League.id)
                    .join(LeagueMember, LeagueMember.league_id == League.id)
                    .where(
                        League.id == league_id,
                        League.season_id == season_id,
                        LeagueMember.user_id == user_id,
                    )
                )
            ).scalar_one_or_none()
            if league is None:
                raise ProblemError(404, "Not found", "No such league")
            members = list(
                (
                    await self.session.execute(
                        select(LeagueMember.user_id).where(LeagueMember.league_id == league_id)
                    )
                ).scalars()
            )
            rows, updated = await self._rows(season_id, members), datetime.now(UTC)

        def entry(row: dict[str, Any]) -> LeaderboardEntry:
            return LeaderboardEntry(**{k: v for k, v in row.items() if k != "user_id"})

        mine = next((r for r in rows if r["user_id"] == user_id), None)
        start = (page - 1) * page_size
        return Leaderboard(
            season=year,
            scope=scope,
            page=page,
            page_size=page_size,
            total_entries=len(rows),
            entries=[entry(r) for r in rows[start : start + page_size]],
            me=entry(mine) if mine else None,
            updated_at=updated,
        )
