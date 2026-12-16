from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from f1_api.auth.jwt import Principal
from f1_api.deps import DbSession
from f1_api.errors import ProblemError
from f1_api.middleware.rate_limit import user_rate_limit
from f1_api.schemas.favorites import (
    FavoriteImport,
    FavoriteImportResult,
    FavoriteKind,
    FavoriteList,
)
from f1_api.services.favorites import (
    MAX_FAVORITES,
    FavoritesLimitError,
    FavoritesService,
    UnknownRefError,
)

router = APIRouter(prefix="/v1/favorites", tags=["favorites"])
# Per user, not per IP: server-side web calls share one address.
User = Annotated[Principal, Depends(user_rate_limit(120, 60))]
Ref = Annotated[str, Path(max_length=100)]


@router.get("", response_model=FavoriteList, operation_id="listFavorites")
async def list_favorites(db: DbSession, user: User) -> FavoriteList:
    return FavoriteList(items=await FavoritesService(db, user.user_id).all())


@router.put("/{kind}/{ref}", status_code=204, operation_id="putFavorite")
async def put_favorite(db: DbSession, user: User, kind: FavoriteKind, ref: Ref) -> Response:
    try:
        await FavoritesService(db, user.user_id).put(kind, ref)
    except UnknownRefError as exc:
        raise ProblemError(404, "Not found", f"No {kind} {ref!r}") from exc
    except FavoritesLimitError as exc:
        raise ProblemError(409, "Conflict", f"At most {MAX_FAVORITES} favorites") from exc
    return Response(status_code=204)


@router.delete("/{kind}/{ref}", status_code=204, operation_id="deleteFavorite")
async def delete_favorite(db: DbSession, user: User, kind: FavoriteKind, ref: Ref) -> Response:
    await FavoritesService(db, user.user_id).delete(kind, ref)
    return Response(status_code=204)


@router.post("/import", response_model=FavoriteImportResult, operation_id="importFavorites")
async def import_favorites(db: DbSession, user: User, body: FavoriteImport) -> FavoriteImportResult:
    return await FavoritesService(db, user.user_id).import_(body.items)
