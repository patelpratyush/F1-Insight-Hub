from f1_api.config import Settings
from f1_api.main import create_app
from httpx import ASGITransport, AsyncClient


async def test_security_headers_on_success_and_error(client: AsyncClient) -> None:
    for path in ("/healthz", "/v1/does-not-exist"):
        r = await client.get(path)
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "default-src 'none'" in r.headers["content-security-policy"]
        assert "strict-transport-security" not in r.headers  # only in production


async def test_hsts_in_production() -> None:
    app = create_app(Settings(environment="production"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/healthz")
    assert r.headers["strict-transport-security"].startswith("max-age=31536000")
