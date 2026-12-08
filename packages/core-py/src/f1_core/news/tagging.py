"""Tag an article with the drivers and teams it mentions."""

from dataclasses import dataclass, field

from f1_core.news.aliases import AliasIndex, normalise_alias
from f1_core.news.normalize import fold_accents


@dataclass(frozen=True)
class Tags:
    drivers: list[str] = field(default_factory=list)
    teams: list[str] = field(default_factory=list)


def tag_article(title: str, excerpt: str, aliases: AliasIndex) -> Tags:
    raw = fold_accents(f"{title}\n{excerpt}")
    text = normalise_alias(raw)
    drivers: set[str] = set()
    teams: set[str] = set()
    if (p := aliases.driver_pattern) is not None:
        drivers.update(aliases.drivers[m] for m in p.findall(text))
    if (p := aliases.team_pattern) is not None:
        teams.update(aliases.teams[m] for m in p.findall(text))
    # Codes are case-sensitive: "HAM" is Hamilton, "ham" is not.
    if (p := aliases.code_pattern) is not None:
        drivers.update(aliases.codes[m] for m in p.findall(raw))
    return Tags(drivers=sorted(drivers), teams=sorted(teams))
