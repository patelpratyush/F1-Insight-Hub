"""Alias dictionary for tagging articles with drivers and teams."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from typing import Protocol

from f1_core.news.normalize import fold_accents

# Names outlets use that differ from the Jolpica constructor name, keyed by constructor ref.
COMMON_TEAM_NAMES: dict[str, tuple[str, ...]] = {
    "red_bull": ("red bull", "red bull racing"),
    "rb": ("racing bulls", "visa cash app rb", "vcarb", "alphatauri"),
    "sauber": ("sauber", "kick sauber", "stake f1"),
    "aston_martin": ("aston martin",),
    "mclaren": ("mclaren",),
    "mercedes": ("mercedes",),
    "ferrari": ("ferrari",),
    "williams": ("williams",),
    "alpine": ("alpine",),
    "haas": ("haas",),
    "audi": ("audi",),
    "cadillac": ("cadillac",),
}
_SUFFIXES = (" f1 team", " racing")


class DriverRow(Protocol):
    @property
    def ref(self) -> str: ...
    @property
    def given_name(self) -> str: ...
    @property
    def family_name(self) -> str: ...
    @property
    def code(self) -> str | None: ...


class TeamRow(Protocol):
    @property
    def ref(self) -> str: ...
    @property
    def name(self) -> str: ...


def normalise_alias(text: str) -> str:
    return " ".join(fold_accents(text).lower().split())


def _pattern(words: Iterable[str], flags: int = 0) -> re.Pattern[str] | None:
    # Longest first so "max verstappen" wins over "verstappen" at the same position.
    alts = sorted(words, key=len, reverse=True)
    if not alts:
        return None
    return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, alts)) + r")(?!\w)", flags)


def _unique(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """alias -> ref, dropping aliases shared by several refs (e.g. two Schumachers)."""
    seen: dict[str, set[str]] = {}
    for alias, ref in pairs:
        if alias:
            seen.setdefault(alias, set()).add(ref)
    return {a: next(iter(refs)) for a, refs in seen.items() if len(refs) == 1}


@dataclass(frozen=True)
class AliasIndex:
    drivers: dict[str, str]  # normalised alias -> driver ref
    teams: dict[str, str]  # normalised alias -> team ref
    codes: dict[str, str]  # uppercase 3-letter code -> driver ref

    @classmethod
    def build(cls, drivers: Iterable[DriverRow], teams: Iterable[TeamRow]) -> "AliasIndex":
        drivers = list(drivers)
        driver_pairs: list[tuple[str, str]] = []
        for d in drivers:
            driver_pairs.append((normalise_alias(f"{d.given_name} {d.family_name}"), d.ref))
            driver_pairs.append((normalise_alias(d.family_name), d.ref))
        team_pairs: list[tuple[str, str]] = []
        for t in teams:
            name = normalise_alias(t.name)
            team_pairs.append((name, t.ref))
            for suffix in _SUFFIXES:
                if name.endswith(suffix):
                    team_pairs.append((name.removesuffix(suffix), t.ref))
            team_pairs.extend((alias, t.ref) for alias in COMMON_TEAM_NAMES.get(t.ref, ()))
        codes = _unique((d.code.upper(), d.ref) for d in drivers if d.code and len(d.code) == 3)
        return cls(drivers=_unique(driver_pairs), teams=_unique(team_pairs), codes=codes)

    # Compiled once per index; cached_property writes __dict__ directly, so frozen is fine.
    @cached_property
    def driver_pattern(self) -> re.Pattern[str] | None:
        return _pattern(self.drivers)

    @cached_property
    def team_pattern(self) -> re.Pattern[str] | None:
        return _pattern(self.teams)

    @cached_property
    def code_pattern(self) -> re.Pattern[str] | None:
        return _pattern(self.codes)
