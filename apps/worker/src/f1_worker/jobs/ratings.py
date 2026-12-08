"""Replay race and qualifying results into rating snapshots (one per race, per model version)."""

import uuid
from collections import defaultdict

from f1_core.ids import uuid7
from f1_core.race_sim import MODEL_VERSION
from f1_core.ratings import (
    Entry,
    RaceOutcome,
    RatingParams,
    Ratings,
    dnf_reason,
    new_season_prior,
    qualifying_update,
    ratings_from_json,
    ratings_to_json,
    update_ratings,
)
from f1_db.base import utcnow
from f1_db.models import Driver, Race, RatingSnapshot, Season, SessionResult, Team
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

FIRST_SEASON = 2018
PARAMS = RatingParams()


async def rebuild_ratings(
    session_factory: async_sessionmaker[AsyncSession],
    through_season: int,
    *,
    from_season: int = FIRST_SEASON,
) -> int:
    """Replay every round with race results from `from_season` (neutral priors) through
    `through_season`, upserting one snapshot per race. Returns the number of snapshots."""
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(
                    Season.id,
                    Season.year,
                    Race.round,
                    SessionResult.session_type,
                    Driver.ref,
                    Team.ref,
                    SessionResult.position,
                    SessionResult.grid,
                    SessionResult.status,
                )
                .join(Race, Race.season_id == Season.id)
                .join(SessionResult, SessionResult.race_id == Race.id)
                .join(Driver, Driver.id == SessionResult.driver_id)
                .join(Team, Team.id == SessionResult.team_id)
                .where(
                    Season.year.between(from_season, through_season),
                    SessionResult.session_type.in_(("Q", "R")),
                )
                .order_by(Season.year, Race.round)
            )
        ).all()
        rounds: dict[tuple[uuid.UUID, int, int], dict[str, list[Entry]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for season_id, year, rnd, kind, driver, team, position, grid, status in rows:
            reason = dnf_reason(status) if kind == "R" and position is None else None
            rounds[(season_id, year, rnd)][kind].append(Entry(driver, team, position, grid, reason))

        ratings, current = Ratings({}, {}), None
        written = 0
        for (season_id, year, rnd), sessions in rounds.items():
            if "R" not in sessions:  # qualifying only: folded in once the race has results
                continue
            if current is not None and year != current:
                ratings = new_season_prior(ratings, PARAMS, year)
            current = year
            if "Q" in sessions:
                ratings = qualifying_update(ratings, RaceOutcome(year, rnd, sessions["Q"]), PARAMS)
            ratings = update_ratings(ratings, RaceOutcome(year, rnd, sessions["R"]), PARAMS)
            data = ratings_to_json(ratings)
            await s.execute(
                insert(RatingSnapshot)
                .values(
                    id=uuid7(),
                    season_id=season_id,
                    after_round=rnd,
                    model_version=MODEL_VERSION,
                    ratings_json=data,
                    created_at=utcnow(),
                )
                .on_conflict_do_update(
                    index_elements=["season_id", "after_round", "model_version"],
                    set_={"ratings_json": data, "created_at": utcnow()},
                )
            )
            written += 1
        await s.commit()
    return written


async def latest_ratings(
    session: AsyncSession, season: int, before_round: int, model_version: str
) -> Ratings:
    """Ratings available before `before_round` of `season`: the latest snapshot of that season,
    else the previous season's last snapshot through the new-season prior, else neutral."""
    snapshot = (
        await session.execute(
            select(RatingSnapshot.ratings_json)
            .join(Season, Season.id == RatingSnapshot.season_id)
            .where(
                Season.year == season,
                RatingSnapshot.after_round < before_round,
                RatingSnapshot.model_version == model_version,
            )
            .order_by(RatingSnapshot.after_round.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if snapshot is not None:
        return ratings_from_json(snapshot)
    previous = (
        await session.execute(
            select(RatingSnapshot.ratings_json)
            .join(Season, Season.id == RatingSnapshot.season_id)
            .where(Season.year < season, RatingSnapshot.model_version == model_version)
            .order_by(Season.year.desc(), RatingSnapshot.after_round.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if previous is None:
        return Ratings({}, {})
    return new_season_prior(ratings_from_json(previous), PARAMS, season)
