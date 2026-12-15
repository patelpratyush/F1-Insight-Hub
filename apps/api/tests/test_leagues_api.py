"""Fantasy leagues: invite codes, idempotent joins, membership and removal."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from auth_fixtures import headers_for
from f1_db.models import FantasyTeam, LeagueMember, Season
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient, Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

YEAR = 1998
Factory = async_sessionmaker[AsyncSession]


@pytest.fixture
async def factory(pg_url: str) -> AsyncIterator[Factory]:
    engine = make_engine(pg_url)
    f = make_session_factory(engine)
    async with f() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        s.add(Season(year=YEAR))
        await s.commit()
    yield f
    await engine.dispose()


async def create(client: AsyncClient, headers: dict[str, str], name: str = "Pit Wall") -> Response:
    return await client.post(
        "/v1/fantasy/leagues", json={"name": name, "season": YEAR}, headers=headers
    )


async def join(client: AsyncClient, headers: dict[str, str], code: str) -> Response:
    return await client.post(
        "/v1/fantasy/leagues/join", json={"invite_code": code}, headers=headers
    )


def problem(r: Response) -> dict[str, Any]:
    body: dict[str, Any] = r.json()
    return {k: body[k] for k in ("type", "title", "status", "detail")}


async def test_create_returns_code_and_owner_is_a_member(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    r = await create(client, auth_headers)
    assert r.status_code == 201, r.text
    league = r.json()
    assert len(league["invite_code"]) == 8
    assert league["is_owner"] is True and league["member_count"] == 1
    assert league["max_members"] == 50 and league["season"] == YEAR
    mine = (await client.get("/v1/fantasy/leagues", headers=auth_headers)).json()
    assert [x["id"] for x in mine] == [league["id"]]


async def test_join_twice_is_200_both_times_and_one_member_row(
    client: AsyncClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    factory: Factory,
) -> None:
    league = (await create(client, auth_headers)).json()
    first = await join(client, other_headers, league["invite_code"])
    second = await join(client, other_headers, league["invite_code"].lower())
    assert first.status_code == second.status_code == 200
    assert second.json()["member_count"] == 2 and second.json()["is_owner"] is False
    async with factory() as s:
        n = (await s.execute(select(func.count()).select_from(LeagueMember))).scalar_one()
    assert n == 2


async def test_wrong_code_is_404_identical_to_malformed(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    await create(client, auth_headers)
    unknown = await join(client, auth_headers, "ZZZZZZZZ")
    malformed = await join(client, auth_headers, "not a code!")
    assert unknown.status_code == malformed.status_code == 404
    assert problem(unknown) == problem(malformed)
    assert unknown.json()["title"] == "Invite not found"


async def test_full_league_is_409(
    client: AsyncClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    factory: Factory,
) -> None:
    league = (await create(client, auth_headers)).json()
    async with factory() as s:
        await s.execute(text("update leagues set max_members = 2"))
        await s.commit()
    assert (await join(client, other_headers, league["invite_code"])).status_code == 200
    third = await join(client, headers_for(), league["invite_code"])
    assert third.status_code == 409 and third.json()["code"] == "FULL"
    # An existing member re-joining a full league is still fine (idempotent).
    assert (await join(client, other_headers, league["invite_code"])).status_code == 200


async def test_non_member_detail_is_404_member_sees_members(
    client: AsyncClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    factory: Factory,
) -> None:
    league = (await create(client, auth_headers)).json()
    url = f"/v1/fantasy/leagues/{league['id']}"
    assert (await client.get(url, headers=other_headers)).status_code == 404
    assert (
        await client.get("/v1/fantasy/leagues/not-a-uuid", headers=other_headers)
    ).status_code in (404, 422)
    await join(client, other_headers, league["invite_code"])
    detail = (await client.get(url, headers=other_headers)).json()
    assert len(detail["members"]) == 2
    assert sum(m["is_owner"] for m in detail["members"]) == 1


async def test_owner_removal_revokes_access(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    league = (await create(client, auth_headers)).json()
    member = headers_for("member-1")
    await join(client, member, league["invite_code"])
    url = f"/v1/fantasy/leagues/{league['id']}"
    assert (await client.delete(f"{url}/members/member-1", headers=auth_headers)).status_code == 204
    assert (await client.get(url, headers=member)).status_code == 404
    assert (await client.get("/v1/fantasy/leagues", headers=member)).json() == []


async def test_member_can_leave_but_not_remove_others_and_owner_cannot_leave(
    client: AsyncClient, factory: Factory
) -> None:
    owner, a, b = headers_for("owner-1"), headers_for("a-1"), headers_for("b-1")
    league = (await create(client, owner)).json()
    for h in (a, b):
        await join(client, h, league["invite_code"])
    url = f"/v1/fantasy/leagues/{league['id']}/members"
    assert (await client.delete(f"{url}/b-1", headers=a)).status_code == 403
    assert (await client.delete(f"{url}/a-1", headers=a)).status_code == 204
    leave = await client.delete(f"{url}/owner-1", headers=owner)
    assert leave.status_code == 409 and leave.json()["code"] == "OWNER_CANNOT_LEAVE"
    assert (await client.delete(f"{url}/nobody", headers=owner)).status_code == 404


async def test_at_most_five_owned_leagues(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    for i in range(5):
        assert (await create(client, auth_headers, f"League {i}")).status_code == 201
    sixth = await create(client, auth_headers, "League 6")
    assert sixth.status_code == 409 and sixth.json()["code"] == "TOO_MANY_LEAGUES"


async def test_validation_and_auth(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    assert (await create(client, auth_headers, "ab")).status_code == 422
    assert (await create(client, auth_headers, "x" * 41)).status_code == 422
    assert (await client.get("/v1/fantasy/leagues")).status_code == 401
    assert (await join(client, {}, "ABCDEFGH")).status_code == 401
    r = await client.post(
        "/v1/fantasy/leagues", json={"name": "Nope", "season": 1999}, headers=auth_headers
    )
    assert r.status_code == 404


async def test_join_is_rate_limited(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    codes = [(await join(client, auth_headers, "ZZZZZZZZ")).status_code for _ in range(11)]
    assert codes == [404] * 10 + [429]


async def test_owner_removal_rotates_code_so_removed_user_cannot_rejoin(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    league = (await create(client, auth_headers)).json()
    old = league["invite_code"]
    member = headers_for("kicked-1")
    await join(client, member, old)
    url = f"/v1/fantasy/leagues/{league['id']}"
    assert (await client.delete(f"{url}/members/kicked-1", headers=auth_headers)).status_code == 204
    again = await join(client, member, old)
    assert again.status_code == 404
    assert problem(again) == problem(await join(client, member, "ZZZZZZZZ"))
    new = (await client.get(url, headers=auth_headers)).json()["invite_code"]
    assert new and new != old
    assert (await join(client, headers_for(), new)).status_code == 200


async def test_voluntary_leave_keeps_the_code(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    league = (await create(client, auth_headers)).json()
    await join(client, headers_for("leaver-1"), league["invite_code"])
    url = f"/v1/fantasy/leagues/{league['id']}"
    leave = await client.delete(f"{url}/members/leaver-1", headers=headers_for("leaver-1"))
    assert leave.status_code == 204
    assert (await client.get(url, headers=auth_headers)).json()["invite_code"] == league[
        "invite_code"
    ]


async def test_only_the_owner_sees_the_invite_code(
    client: AsyncClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    factory: Factory,
) -> None:
    league = (await create(client, auth_headers)).json()
    joined = (await join(client, other_headers, league["invite_code"])).json()
    assert joined["invite_code"] is None
    detail = (await client.get(f"/v1/fantasy/leagues/{league['id']}", headers=other_headers)).json()
    assert detail["invite_code"] is None
    listed = (await client.get("/v1/fantasy/leagues", headers=other_headers)).json()
    assert listed[0]["invite_code"] is None
    owner_list = (await client.get("/v1/fantasy/leagues", headers=auth_headers)).json()
    assert owner_list[0]["invite_code"] == league["invite_code"]


async def test_former_players_do_not_take_seats_but_stay_on_the_board(
    client: AsyncClient, auth_headers: dict[str, str], factory: Factory
) -> None:
    league = (await create(client, auth_headers)).json()
    async with factory() as s:
        # Better Auth owns auth."user" in production; the leaderboard reads display names.
        await s.execute(
            text(
                'create table if not exists auth."user"'
                " (id text primary key, name text, email text)"
            )
        )
        season_id = (await s.execute(select(Season.id).where(Season.year == YEAR))).scalar_one()
        placeholder = "deleted:" + "0" * 32  # as left by the account purge
        league_id = uuid.UUID(league["id"])  # the column is UUID; a str breaks bulk-insert matching
        s.add_all(LeagueMember(league_id=league_id, user_id=f"seat-{i}") for i in range(48))
        s.add(LeagueMember(league_id=league_id, user_id=placeholder))
        s.add(
            FantasyTeam(
                user_id=placeholder, season_id=season_id, name="Former player", captain_ref="x"
            )
        )
        await s.commit()
    # 50 rows at max_members 50, but only 49 seats taken: one more real member fits.
    assert (await join(client, headers_for(), league["invite_code"])).status_code == 200
    assert (await join(client, headers_for(), league["invite_code"])).json()["code"] == "FULL"
    detail = (await client.get(f"/v1/fantasy/leagues/{league['id']}", headers=auth_headers)).json()
    assert detail["member_count"] == 50
    assert "deleted:" not in str(detail)
    board = await client.get(
        "/v1/fantasy/leaderboard",
        params={"season": YEAR, "scope": f"league:{league['id']}"},
        headers=auth_headers,
    )
    assert board.status_code == 200, board.text
    assert "Former player" in [e["team_name"] for e in board.json()["entries"]]
    assert "deleted:" not in board.text
