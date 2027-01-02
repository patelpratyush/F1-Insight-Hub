import re
from pathlib import Path

from f1_core.teams import TEAM_COLORS, team_color


def test_known_team_color() -> None:
    assert team_color("mclaren") == "#FF8000"


def test_unknown_team_falls_back_to_f1_red() -> None:
    assert team_color("unknown") == "#E10600"


def test_the_site_carries_the_same_colours() -> None:
    web = Path(__file__).resolve().parents[3] / "apps/web/src/lib/team-colors.ts"
    assert dict(re.findall(r'^  (\w+): "(#\w+)",$', web.read_text(), re.M)) == TEAM_COLORS
