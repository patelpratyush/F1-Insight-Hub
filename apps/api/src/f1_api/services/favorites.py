import re

from f1_db.models import Driver, Race, Season, Team
from f1_db.models import Favorite as FavoriteRow
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.schemas.favorites import (
    Favorite,
    FavoriteImportResult,
    FavoriteRef,
    SkippedFavorite,
)

MAX_FAVORITES = 100
RACE_REF = re.compile(r"^(\d{4})-(\d{1,2})$")


class FavoritesLimitError(Exception):
    pass


class UnknownRefError(Exception):
    pass


class FavoritesService:
    def __init__(self, session: AsyncSession, user_id: str) -> None:
        self.session = session
        self.user_id = user_id

    async def ref_exists(self, kind: str, ref: str) -> bool:
        if kind == "driver":
            q = select(Driver.id).where(Driver.ref == ref)
        elif kind == "team":
            q = select(Team.id).where(Team.ref == ref)
        else:
            m = RACE_REF.match(ref)
            if m is None:
                return False
            q = (
                select(Race.id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == int(m[1]), Race.round == int(m[2]))
            )
        return (await self.session.execute(q.limit(1))).first() is not None

    async def _lock(self) -> None:
        """Serialise count-then-insert per user so concurrent writes cannot pass the cap;
        released at commit or rollback."""
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtext("fav:" + self.user_id)))
        )

    async def _keys(self) -> set[tuple[str, str]]:
        rows = await self.session.execute(
            select(FavoriteRow.kind, FavoriteRow.ref).where(FavoriteRow.user_id == self.user_id)
        )
        return {(k, r) for k, r in rows}

    async def all(self) -> list[Favorite]:
        rows = await self.session.execute(
            select(FavoriteRow)
            .where(FavoriteRow.user_id == self.user_id)
            .order_by(FavoriteRow.kind, FavoriteRow.ref)
        )
        return [Favorite.model_validate(f, from_attributes=True) for f in rows.scalars()]

    async def _insert(self, kind: str, ref: str) -> None:
        await self.session.execute(
            insert(FavoriteRow)
            .values(user_id=self.user_id, kind=kind, ref=ref)
            .on_conflict_do_nothing()
        )

    async def put(self, kind: str, ref: str) -> None:
        await self._lock()
        existing = await self._keys()
        if (kind, ref) in existing:
            return
        if not await self.ref_exists(kind, ref):
            raise UnknownRefError
        if len(existing) >= MAX_FAVORITES:
            raise FavoritesLimitError
        await self._insert(kind, ref)
        await self.session.commit()

    async def delete(self, kind: str, ref: str) -> None:
        await self.session.execute(
            delete(FavoriteRow).where(
                FavoriteRow.user_id == self.user_id,
                FavoriteRow.kind == kind,
                FavoriteRow.ref == ref,
            )
        )
        await self.session.commit()

    async def import_(self, items: list[FavoriteRef]) -> FavoriteImportResult:
        await self._lock()
        keys = await self._keys()
        imported = present = 0
        skipped: list[SkippedFavorite] = []
        for item in items:
            if (item.kind, item.ref) in keys:
                present += 1
            elif not await self.ref_exists(item.kind, item.ref):
                skipped.append(SkippedFavorite(kind=item.kind, ref=item.ref, reason="unknown"))
            elif len(keys) >= MAX_FAVORITES:
                skipped.append(SkippedFavorite(kind=item.kind, ref=item.ref, reason="limit"))
            else:
                await self._insert(item.kind, item.ref)
                keys.add((item.kind, item.ref))
                imported += 1
        await self.session.commit()
        return FavoriteImportResult(imported=imported, already_present=present, skipped=skipped)
