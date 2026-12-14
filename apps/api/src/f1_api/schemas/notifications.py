from functools import cache
from typing import Annotated, Self
from zoneinfo import available_timezones

from f1_core.notifications.events import EventType
from pydantic import BaseModel, Field, field_validator, model_validator

HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["22:00"])]
B64Url = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+={0,2}$")]


@cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


class NotificationPrefsIn(BaseModel):
    email_enabled: bool
    push_enabled: bool
    topics: dict[EventType, bool]  # missing topics are off
    timezone: str = Field(max_length=64)
    quiet_start: HHMM | None
    quiet_end: HHMM | None
    urgent_override: bool

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _timezones():
            raise ValueError("unknown IANA time zone")
        return v

    @model_validator(mode="after")
    def _quiet_pair(self) -> Self:
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("quiet_start and quiet_end must both be set or both be null")
        return self


class NotificationPrefsOut(NotificationPrefsIn):
    email_available: bool
    push_available: bool


class PushKeys(BaseModel):
    p256dh: B64Url
    auth: B64Url


class PushSubscribe(BaseModel):
    # Checked and canonicalised by canonical_push_endpoint in the router (needs settings).
    endpoint: str = Field(max_length=2048)
    keys: PushKeys


class PushUnsubscribe(BaseModel):
    endpoint: str = Field(max_length=2048)


class VapidKey(BaseModel):
    public_key: str | None


class UnsubscribeResult(BaseModel):
    detail: str
