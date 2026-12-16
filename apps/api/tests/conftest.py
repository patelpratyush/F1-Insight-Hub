import os
import subprocess
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import pytest
from asgi_lifespan import LifespanManager
from auth_fixtures import headers_for, trusting_verifier
from f1_api.config import Settings
from f1_api.main import create_app
from httpx import ASGITransport, AsyncClient
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

DB_DIR = Path(__file__).resolve().parents[3] / "packages" / "db-py"


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg:
        url = pg.get_connection_url()
        subprocess.run(
            ["alembic", "upgrade", "head"],  # noqa: S607
            cwd=DB_DIR,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
        )
        yield url


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    with RedisContainer("redis:7-alpine") as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/0"


@pytest.fixture
def settings(pg_url: str, redis_url: str) -> Settings:
    return Settings(
        environment="test",
        database_url=pg_url,
        redis_url=redis_url,
        auth_issuer="http://auth.test",
        auth_jwks_url="http://auth.test/jwks",
        cors_origins=["http://localhost:3000"],
        response_cache_ttl=0,  # tests mutate data between requests; test_response_cache covers it
    )


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.verifier = trusting_verifier()  # accepts auth_fixtures.make_token tokens
        yield c


@pytest.fixture
def auth_headers() -> dict[str, str]:
    headers: dict[str, str] = headers_for()  # a fresh user per test
    return headers


@pytest.fixture
def other_headers() -> dict[str, str]:
    headers: dict[str, str] = headers_for()
    return headers


@pytest.fixture(scope="session")
def s3_endpoint() -> Iterator[str]:
    # SeaweedFS (S3-compatible), as in docker-compose; MinIO images are no longer pullable.
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.waiting_utils import wait_for_logs

    container = (
        DockerContainer("chrislusf/seaweedfs:4.53")
        .with_command("mini -dir=/data -s3.port=9000")
        .with_env("AWS_ACCESS_KEY_ID", "test")
        .with_env("AWS_SECRET_ACCESS_KEY", "test12345")
        .with_exposed_ports(9000)
    )
    with container:
        wait_for_logs(container, "S3", timeout=60)
        yield f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9000)}"


@pytest.fixture
def user_headers() -> Callable[[str], dict[str, str]]:
    """user_headers("u1") -> Authorization header for user u1 (a token `client` accepts)."""

    def make(user_id: str) -> dict[str, str]:
        return dict(headers_for(user_id))

    return make
