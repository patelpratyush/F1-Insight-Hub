import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
from f1_worker.sources.jolpica import JolpicaClient

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "driver_standings_2025.json").read_text()
)
URL = "https://api.jolpi.ca/ergast/f1/2025/driverStandings.json"


@respx.mock
async def test_parses_standings_with_fractional_points() -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    rows = await JolpicaClient().driver_standings(2025)
    assert len(rows) == 2
    assert rows[0].driver_ref == "norris"
    assert rows[0].points == Decimal("423.5")
    assert rows[0].team_ref == "mclaren"
    assert rows[0].round == 24


@respx.mock
async def test_empty_standings_list_returns_empty() -> None:
    empty = {"MRData": {"StandingsTable": {"season": "2030", "StandingsLists": []}}}
    respx.get("https://api.jolpi.ca/ergast/f1/2030/driverStandings.json").mock(
        return_value=httpx.Response(200, json=empty)
    )
    assert await JolpicaClient().driver_standings(2030) == []


@respx.mock
async def test_retries_429_then_succeeds() -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json=FIXTURE),
        ]
    )
    rows = await JolpicaClient(retry_wait=0).driver_standings(2025)
    assert route.call_count == 2 and len(rows) == 2


@respx.mock
async def test_persistent_500_raises_after_three_attempts() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        await JolpicaClient(retry_wait=0).driver_standings(2025)
    assert route.call_count == 3


@respx.mock
async def test_backoff_is_exponential_and_honours_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("f1_worker.sources.jolpica.asyncio.sleep", fake_sleep)
    respx.get(URL).mock(return_value=httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        await JolpicaClient(retry_wait=0.5).driver_standings(2025)
    assert sleeps == [0.5, 1.0]

    sleeps.clear()
    respx.get(URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "2"}),
            httpx.Response(200, json=FIXTURE),
        ]
    )
    await JolpicaClient(retry_wait=0.5).driver_standings(2025)
    assert sleeps == [2.0]


@respx.mock
async def test_parses_the_season_entry_list() -> None:
    base = "https://api.jolpi.ca/ergast/f1/2027"
    driver = {"driverId": "rookie", "givenName": "New", "familyName": "Face"}
    known = driver | {
        "driverId": "norris",
        "code": "NOR",
        "permanentNumber": "4",
        "nationality": "British",
    }
    drivers = {"MRData": {"DriverTable": {"season": "2027", "Drivers": [known, driver]}}}
    teams = {
        "MRData": {
            "ConstructorTable": {
                "Constructors": [
                    {"constructorId": "mclaren", "name": "McLaren", "nationality": "British"}
                ]
            }
        }
    }
    respx.get(f"{base}/drivers.json?limit=100").mock(return_value=httpx.Response(200, json=drivers))
    respx.get(f"{base}/constructors.json?limit=100").mock(
        return_value=httpx.Response(200, json=teams)
    )
    entry = await JolpicaClient().entry_list(2027)
    assert [(d.ref, d.code, d.number) for d in entry.drivers] == [
        ("norris", "NOR", 4),
        ("rookie", None, None),
    ]
    assert [(t.ref, t.name) for t in entry.teams] == [("mclaren", "McLaren")]


@respx.mock
async def test_qualifying_rows_keep_their_position() -> None:
    """Jolpica's qualifying rows have `position` but no `positionText`."""
    row = {
        "number": "4",
        "position": "1",
        "Driver": {"driverId": "norris", "givenName": "Lando", "familyName": "Norris"},
        "Constructor": {"constructorId": "mclaren", "name": "McLaren"},
        "Q1": "1:15.912",
    }
    body = {"MRData": {"RaceTable": {"Races": [{"QualifyingResults": [row]}]}}}
    respx.get("https://api.jolpi.ca/ergast/f1/2025/1/qualifying.json").mock(
        return_value=httpx.Response(200, json=body)
    )
    assert [r.position for r in await JolpicaClient().qualifying(2025, 1)] == [1]
