import os
import subprocess
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from f1_db.session import make_engine
from f1_db.storage import ObjectStore
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.postgres import PostgresContainer

DB_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg:
        url = pg.get_connection_url()
        env = {**os.environ, "DATABASE_URL": url}
        subprocess.run(["alembic", "upgrade", "head"], cwd=DB_DIR, env=env, check=True)  # noqa: S607
        yield url


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    eng = make_engine(database_url)
    yield eng
    await eng.dispose()


@pytest.fixture(scope="session")
def s3_endpoint() -> Iterator[str]:
    # SeaweedFS (S3-compatible) instead of MinIO, matching docker-compose (MinIO images are
    # no longer pullable from Docker Hub/quay).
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
def store(s3_endpoint: str) -> ObjectStore:
    import uuid

    import boto3

    bucket = f"t-{uuid.uuid4().hex[:12]}"
    s3 = boto3.client(
        "s3",
        endpoint_url=s3_endpoint,
        aws_access_key_id="test",
        aws_secret_access_key="test12345",  # noqa: S106 - throwaway test container
        region_name="us-east-1",
    )
    for attempt in range(30):  # the S3 gateway can lag the log line slightly
        try:
            s3.create_bucket(Bucket=bucket)
            break
        except Exception:
            if attempt == 29:
                raise
            import time

            time.sleep(1)
    return ObjectStore(s3_endpoint, "test", "test12345", bucket)
