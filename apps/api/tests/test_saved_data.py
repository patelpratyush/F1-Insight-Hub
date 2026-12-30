import hashlib
import importlib.util
import json
import re
from argparse import Namespace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from seed import YEAR, seed_season

ROOT = Path(__file__).resolve().parents[3]
SAVED = ROOT / "apps" / "web" / "public" / "saved"
PUBLIC = re.compile(
    r"^/v1/(calendar|standings/(drivers|constructors)|meta/freshness|teams/\w+|drivers/\w+"
    r"|races/\d+/\d+(/strategy)?|strategy/tracks/\d+/\d+"
    r"|predictions/(backtests|\d+/\d+(/history)?|runs/[\w-]+/(simulation|explanation))"
    r"|telemetry/(sessions|\d+/\d+/\w+/(laps|circuit|track|path|compare|corners)))(\?|$)"
)


def script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "apps/api/scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_browsers_strategy_numbers_are_the_models() -> None:
    """Run export_saved_data.py and strategy_golden.py after changing the strategy model."""
    # Through JSON, as the browser sees them.
    want = json.loads(json.dumps(script("export_saved_data").strategy_model()))
    assert json.loads((SAVED / "strategy-model.json").read_text()) == want
    golden = script("strategy_golden")
    assert json.loads(golden.OUT.read_text()) == json.loads(json.dumps(golden.golden()))


def test_saved_files_are_whole_public_and_named_by_their_content() -> None:
    index = json.loads((SAVED / "index.json").read_text())
    assert index["taken_at"] and (SAVED / index["notice"]).is_file()
    for name in set(index["files"].values()):
        body = (SAVED / "d" / f"{name}.json").read_bytes()
        assert hashlib.sha256(body).hexdigest()[:20] == name
        assert not re.search(rb'"(email|user_id|token|password|session_token)"', body)
    assert {p.stem for p in (SAVED / "d").iterdir()} == set(index["files"].values())
    assert [k for k in index["files"] if not PUBLIC.match(k)] == []


def test_saved_data_covers_what_the_site_shows_without_an_api() -> None:
    index = json.loads((SAVED / "index.json").read_text())
    files = index["files"]

    def body(key: str) -> Any:
        return json.loads((SAVED / "d" / f"{files[key]}.json").read_text())

    assert len(index["sessions"]) >= 2
    for session in index["sessions"]:
        kinds = {k.split("/")[-1].split("?")[0] for k in files if f"/telemetry/{session}/" in k}
        assert kinds == {"laps", "circuit", "track", "path", "compare", "corners"}
    calendar = body("/v1/calendar")
    for race in calendar:
        assert f"/v1/races/{race['season']}/{race['round']}" in files
        assert f"/v1/strategy/tracks/{race['season']}/{race['round']}" in files
    for row in body("/v1/standings/drivers"):
        assert f"/v1/drivers/{row['driver']['ref']}" in files
        assert f"/v1/teams/{row['team']['ref']}" in files
    assert any(k.endswith("/simulation") for k in files)


async def test_export_stores_answers_as_the_api_gave_them(
    pg_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    await seed_season(pg_url)
    monkeypatch.setenv("DATABASE_URL", pg_url)
    monkeypatch.setenv("S3_BUCKET", "")
    export = script("export_saved_data")
    args = Namespace(
        api_url=None, seasons=[YEAR], sessions=[f"{YEAR}/1/Q"], cars=2, out=tmp_path / "saved"
    )
    assert await export.main(args) == 0
    index = json.loads((tmp_path / "saved" / "index.json").read_text())
    key = f"/v1/races/{YEAR}/1"
    race = json.loads((tmp_path / "saved" / "d" / f"{index['files'][key]}.json").read_text())
    assert race["name"] == "GP One" and race["results"]
    assert index["sessions"] == [] and "left out" in capsys.readouterr().out
    # A second export replaces the first and leaves no stray files.
    (tmp_path / "saved" / "d" / "old.json").write_text("{}")
    assert await export.main(args) == 0
    assert not (tmp_path / "saved" / "d" / "old.json").exists()


def test_parameter_order_does_not_matter() -> None:
    key_for = script("export_saved_data").key_for
    assert key_for("/x", {"b": "n:2", "a": 1}) == "/x?a=1&b=n%3A2"
    assert key_for("/x", {}) == "/x"
