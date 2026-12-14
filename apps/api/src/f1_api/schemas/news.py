import uuid
from datetime import datetime

from pydantic import BaseModel


class NewsSourceLink(BaseModel):
    name: str
    url: str


class NewsTags(BaseModel):
    drivers: list[str]
    teams: list[str]


class NewsItem(BaseModel):
    id: uuid.UUID
    title: str
    excerpt: str  # plain text, never HTML
    image_url: str | None
    published_at: datetime
    sources: list[NewsSourceLink]
    tags: NewsTags


class NewsPage(BaseModel):
    items: list[NewsItem]
    next_cursor: str | None
