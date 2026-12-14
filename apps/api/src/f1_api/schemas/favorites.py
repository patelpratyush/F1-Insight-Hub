from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

FavoriteKind = Literal["driver", "team", "race"]


class Favorite(BaseModel):
    kind: FavoriteKind
    ref: str  # driver/team ref, or "<season>-<round>" for a race
    created_at: datetime


class FavoriteList(BaseModel):
    items: list[Favorite]


class FavoriteRef(BaseModel):
    kind: FavoriteKind
    ref: str = Field(max_length=100)


class FavoriteImport(BaseModel):
    items: list[FavoriteRef] = Field(max_length=100)


class SkippedFavorite(BaseModel):
    kind: FavoriteKind
    ref: str
    reason: Literal["unknown", "limit"]


class FavoriteImportResult(BaseModel):
    imported: int
    already_present: int
    skipped: list[SkippedFavorite]
