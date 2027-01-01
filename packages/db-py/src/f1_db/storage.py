"""S3-compatible object storage (Cloudflare R2 in production, SeaweedFS locally)."""

import asyncio
from functools import cached_property
from pathlib import Path
from typing import Any

_MISSING = {"NoSuchKey", "404", "NotFound"}


class StoreUnavailableError(OSError):
    """The storage didn't answer, or answered that it can't right now. Trying later may work."""


class ObjectStore:
    def __init__(
        self,
        endpoint: str | None,
        access_key: str,
        secret_key: str,
        bucket: str,
        *,
        connect_timeout: float = 5,
        read_timeout: float = 30,
        attempts: int = 4,
    ) -> None:
        self.bucket = bucket
        self._access = (endpoint, access_key, secret_key)
        self._patience = (connect_timeout, read_timeout, attempts)

    @cached_property
    def _s3(self) -> Any:
        # Imported on first use: boto3 is slow to load and most requests never read a file.
        import boto3
        from botocore.client import Config

        endpoint, access_key, secret_key = self._access
        connect_timeout, read_timeout, attempts = self._patience
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                retries={"total_max_attempts": attempts},
                connect_timeout=connect_timeout,
                read_timeout=read_timeout,
            ),
        )

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self._s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def put_file(self, key: str, path: Path) -> None:
        # upload_file streams and goes multipart for large files (database dumps).
        self._s3.upload_file(str(path), self.bucket, key)

    def get_file(self, key: str, path: Path) -> None:
        self._s3.download_file(self.bucket, key, str(path))

    def delete(self, key: str) -> None:
        self._s3.delete_object(Bucket=self.bucket, Key=key)

    def get_bytes(self, key: str) -> bytes:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return bytes(self._s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())
        except ClientError as exc:
            if exc.response["Error"]["Code"] in _MISSING:
                raise KeyError(key) from exc
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
            if status >= 500 or status == 429:
                raise StoreUnavailableError(f"storage answered {status}") from exc
            raise
        except BotoCoreError as exc:  # no connection, a timeout, or a file cut off midway
            raise StoreUnavailableError(type(exc).__name__) from exc

    def exists(self, key: str) -> bool:
        try:
            self._s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except self._s3.exceptions.ClientError as exc:
            if exc.response["Error"]["Code"] in _MISSING:
                return False
            raise

    def list_prefix(self, prefix: str) -> list[str]:
        keys: list[str] = []
        for page in self._s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=prefix
        ):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
        return sorted(keys)

    async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(self.put_bytes, key, data, content_type)

    async def aget_bytes(self, key: str) -> bytes:
        return await asyncio.to_thread(self.get_bytes, key)

    async def alist_prefix(self, prefix: str) -> list[str]:
        return await asyncio.to_thread(self.list_prefix, prefix)
