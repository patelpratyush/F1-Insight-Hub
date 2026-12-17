from f1_api.config import Settings
from f1_api.main import create_app
from httpx import ASGITransport, AsyncClient

PREVIEW = r"https://f1-insight-[a-z0-9-]+-patelpratyushs-projects\.vercel\.app"
PROD = "https://f1-insight-hub.vercel.app"
PREVIEW_ORIGIN = "https://f1-insight-ogbbl7lwe-patelpratyushs-projects.vercel.app"


async def preflight(origin: str, regex: str = "") -> str | None:
    cfg = Settings(environment="test", cors_origins=[PROD], cors_origin_regex=regex)
    transport = ASGITransport(app=create_app(cfg))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        resp = await c.options(
            "/v1/strategy/simulate",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
    allowed: str | None = resp.headers.get("access-control-allow-origin")
    return allowed


async def test_listed_origin_is_allowed() -> None:
    assert await preflight(PROD) == PROD


async def test_preview_origins_are_refused_by_default() -> None:
    assert await preflight(PREVIEW_ORIGIN) is None


async def test_preview_origins_match_the_configured_pattern() -> None:
    assert await preflight(PREVIEW_ORIGIN, PREVIEW) == PREVIEW_ORIGIN


async def test_pattern_must_match_the_whole_origin() -> None:
    for origin in (
        "https://f1-insight-x-patelpratyushs-projects.vercel.app.evil.com",
        "https://evil.com/https://f1-insight-x-patelpratyushs-projects.vercel.app",
        "https://f1-insight-x-someoneelse-projects.vercel.app",
    ):
        assert await preflight(origin, PREVIEW) is None, origin
