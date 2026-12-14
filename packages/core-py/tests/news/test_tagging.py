from dataclasses import dataclass

from f1_core.news.aliases import AliasIndex
from f1_core.news.tagging import Tags, tag_article


@dataclass
class D:
    ref: str
    given_name: str
    family_name: str
    code: str | None


@dataclass
class T:
    ref: str
    name: str


DRIVERS = [
    D("max_verstappen", "Max", "Verstappen", "VER"),
    D("perez", "Sergio", "Pérez", "PER"),
    D("hamilton", "Lewis", "Hamilton", "HAM"),
    D("bottas", "Valtteri", "Bottas", "BOT"),
    D("leclerc", "Charles", "Leclerc", "LEC"),
    D("mick_schumacher", "Mick", "Schumacher", "MSC"),
    D("michael_schumacher", "Michael", "Schumacher", None),
]
TEAMS = [
    T("red_bull", "Red Bull"),
    T("ferrari", "Ferrari"),
    T("haas", "Haas F1 Team"),
    T("rb", "RB F1 Team"),
]
IDX = AliasIndex.build(DRIVERS, TEAMS)


def test_tags_driver_by_family_name_ignoring_accents() -> None:
    assert tag_article("Perez signs new deal", "", IDX).drivers == ["perez"]
    assert tag_article("PÉREZ on pole", "", IDX).drivers == ["perez"]


def test_full_name_matches() -> None:
    assert tag_article("", "An interview with Max Verstappen.", IDX).drivers == ["max_verstappen"]


def test_code_alias_only_matches_uppercase_standalone() -> None:
    assert tag_article("HAM fastest in FP1", "", IDX).drivers == ["hamilton"]
    assert tag_article("A ham sandwich and a bot", "", IDX) == Tags(drivers=[], teams=[])
    assert tag_article("SHAMELESS", "", IDX).drivers == []


def test_team_tagging_and_multiple_drivers() -> None:
    tags = tag_article(
        "Leclerc and Hamilton lead Ferrari one-two",
        "Red Bull's Verstappen third; Haas struggle",
        IDX,
    )
    assert tags.drivers == ["hamilton", "leclerc", "max_verstappen"]
    assert tags.teams == ["ferrari", "haas", "red_bull"]


def test_short_team_names_from_suffix_and_common_names() -> None:
    assert tag_article("Racing Bulls confirm line-up", "", IDX).teams == ["rb"]
    assert tag_article("RB F1 Team news", "", IDX).teams == ["rb"]


def test_ambiguous_family_name_needs_full_name() -> None:
    assert tag_article("Schumacher returns", "", IDX).drivers == []
    assert tag_article("Mick Schumacher returns", "", IDX).drivers == ["mick_schumacher"]


def test_word_boundaries() -> None:
    assert tag_article("Ferraris everywhere", "", IDX).teams == []


def test_no_matches_returns_empty_tags() -> None:
    assert tag_article("Weather forecast for the weekend", "", IDX) == Tags(drivers=[], teams=[])
