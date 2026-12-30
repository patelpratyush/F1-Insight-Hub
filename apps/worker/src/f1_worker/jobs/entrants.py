"""Who drove which car number in a session.

OpenF1 names cars by number, and numbers change hands: the champion may carry 1, and Norris and
Verstappen both swapped theirs between 2025 and 2026. `drivers.number` only knows today's, so the
session's own entry list decides."""

import unicodedata
import uuid
from collections.abc import Iterable
from typing import Any

import structlog
from f1_db.models import Driver, Race, Season, SessionResult
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()


def _plain(name: str | None) -> str:
    folded = unicodedata.normalize("NFKD", name or "")
    return "".join(c for c in folded if not unicodedata.combining(c)).casefold().strip()


async def drivers_by_number(
    s: AsyncSession, race_id: uuid.UUID, entries: Iterable[dict[str, Any]]
) -> dict[int, uuid.UUID]:
    """Car number -> driver, from OpenF1's `drivers` rows for the session. Codes get reused across
    eras, so drivers with a result in this race are looked at first.

    Without an entry list the current numbers are used, but only in the newest season: in any
    other they may belong to someone else, and no lap is better than another driver's."""
    racing = set(
        (
            await s.execute(select(SessionResult.driver_id).where(SessionResult.race_id == race_id))
        ).scalars()
    )
    everyone = (
        await s.execute(select(Driver.id, Driver.code, Driver.family_name, Driver.number))
    ).all()

    def only(matches: list[uuid.UUID]) -> uuid.UUID | None:
        here = [d for d in matches if d in racing]
        found = here or matches
        return found[0] if len(found) == 1 else None

    out: dict[int, uuid.UUID] = {}
    entries = list(entries)
    if not entries:
        year = select(Season.year).join(Race, Race.season_id == Season.id).where(Race.id == race_id)
        newest = select(func.max(Season.year))
        if (await s.execute(year)).scalar_one() != (await s.execute(newest)).scalar_one():
            log.warning("entry_list_missing", race_id=str(race_id))
            return {}
        for number in {r.number for r in everyone if r.number is not None}:
            if did := only([r.id for r in everyone if r.number == number]):
                out[number] = did
        return out
    for e in entries:
        if (number := e.get("driver_number")) is None:
            continue
        code, name = e.get("name_acronym"), _plain(e.get("last_name"))
        did = only([r.id for r in everyone if code and r.code == code]) or only(
            [r.id for r in everyone if name and _plain(r.family_name) == name]
        )
        if did is None:
            log.warning("driver_not_known", number=number, code=code)
        else:
            out[int(number)] = did
    return out
