"""Leaderboard ranking with stable tiebreaks, and rank movement over the last round."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

Trend = Literal["up", "down", "same"]


@dataclass(frozen=True)
class TeamTotals:
    team_id: str
    name: str
    created_at: datetime
    per_race: dict[int, int]  # round -> points


@dataclass(frozen=True)
class RankedTeam:
    rank: int
    team_id: str
    name: str
    created_at: datetime
    total: int
    wins: int  # rounds where the team had (or shared) the top score
    best: int  # best single round


def rank(entries: list[TeamTotals]) -> list[RankedTeam]:
    """Total desc, then race wins, then best round, then earliest creation. Teams share a
    rank only when every tiebreak is equal (standard competition ranking: 1, 1, 3)."""
    top: dict[int, int] = {}
    for e in entries:
        for rnd, pts in e.per_race.items():
            top[rnd] = max(top.get(rnd, pts), pts)
    rows = [
        RankedTeam(
            rank=0,
            team_id=e.team_id,
            name=e.name,
            created_at=e.created_at,
            total=sum(e.per_race.values()),
            wins=sum(pts == top[rnd] for rnd, pts in e.per_race.items()),
            best=max(e.per_race.values(), default=0),
        )
        for e in entries
    ]

    def key(r: RankedTeam) -> tuple[int, int, int, datetime]:
        return (-r.total, -r.wins, -r.best, r.created_at)

    rows.sort(key=lambda r: (*key(r), r.team_id))
    out: list[RankedTeam] = []
    for i, r in enumerate(rows):
        same = out and key(out[-1]) == key(r)
        out.append(RankedTeam(**{**r.__dict__, "rank": out[-1].rank if same else i + 1}))
    return out


def trends(entries: list[TeamTotals]) -> dict[str, Trend]:
    """Rank movement caused by the latest round: compare with the ranking before it."""
    last = max((rnd for e in entries for rnd in e.per_race), default=None)
    now = {r.team_id: r.rank for r in rank(entries)}
    before_entries = [
        TeamTotals(
            e.team_id, e.name, e.created_at, {k: v for k, v in e.per_race.items() if k != last}
        )
        for e in entries
    ]
    before = {r.team_id: r.rank for r in rank(before_entries)}
    return {
        t: "up" if now[t] < before[t] else "down" if now[t] > before[t] else "same" for t in now
    }
