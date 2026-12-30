from typing import Any

from f1_db.models import AdminAudit, Race, ScoringRule
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.errors import ProblemError
from f1_api.schemas.fantasy_admin import RescoreIn, RulesIn, RulesVersionOut


class FantasyAdminService:
    """Every action writes its admin_audit row in the same transaction as the change."""

    def __init__(self, session: AsyncSession, actor: str) -> None:
        self.session, self.actor = session, actor

    def _audit(self, action: str, payload: dict[str, Any]) -> None:
        self.session.add(AdminAudit(actor_user_id=self.actor, action=action, payload=payload))

    async def _lock_rules(self) -> None:
        # Version numbering and activation must not interleave between two admins.
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended("scoring_rules", 0)))
        )

    async def create_rules(self, body: RulesIn) -> RulesVersionOut:
        await self._lock_rules()
        latest = (await self.session.execute(select(func.max(ScoringRule.version)))).scalar_one()
        version = (latest or 0) + 1
        rules = body.model_dump()
        self.session.add(ScoringRule(version=version, rules_json=rules, active=False))
        self._audit("rules.create", {"version": version, "rules": rules})
        await self.session.commit()
        return RulesVersionOut(version=version, active=False)

    async def activate(self, version: int) -> RulesVersionOut:
        await self._lock_rules()
        exists = (
            await self.session.execute(select(ScoringRule.id).where(ScoringRule.version == version))
        ).scalar_one_or_none()
        if exists is None:
            raise ProblemError(404, "Not found", f"No rules version {version}")
        await self.session.execute(
            update(ScoringRule).where(ScoringRule.active).values(active=False)
        )
        await self.session.execute(
            update(ScoringRule).where(ScoringRule.version == version).values(active=True)
        )
        self._audit("rules.activate", {"version": version})
        await self.session.commit()
        return RulesVersionOut(version=version, active=True)

    async def rescore(self, body: RescoreIn, redis_url: str) -> None:
        if not redis_url:
            raise ProblemError(
                503, "No job queue", "Run the scheduled-jobs workflow with the rescore job instead"
            )
        if await self.session.get(Race, body.race_id) is None:
            raise ProblemError(404, "Not found", "No such race")
        known = (
            await self.session.execute(
                select(ScoringRule.id).where(ScoringRule.version == body.rules_version)
            )
        ).scalar_one_or_none()
        if known is None:
            raise ProblemError(404, "Not found", f"No rules version {body.rules_version}")
        self._audit("fantasy.rescore", body.model_dump(mode="json"))
        await self.session.commit()
        from arq import create_pool
        from arq.connections import RedisSettings

        # Scoring runs in the worker (rescore_task): new rows for this version, old rows kept.
        pool = await create_pool(RedisSettings.from_dsn(redis_url))
        try:
            await pool.enqueue_job(
                "rescore_task",
                str(body.race_id),
                body.rules_version,
                _job_id=f"rescore:{body.race_id}:{body.rules_version}",
            )
        finally:
            await pool.aclose()
