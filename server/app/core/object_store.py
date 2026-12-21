"""附件对象存储适配：本地磁盘 / S3 兼容服务（MinIO、阿里云 OSS）。

新附件 key 为 attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>；
历史 uploads/ 前缀始终走本地磁盘，保证旧图片兼容。
"""

from __future__ import annotations

import asyncio
import logging
import mimetypes
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.storage import Storage

logger = logging.getLogger(__name__)

_INLINE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/bmp",
    "application/pdf",
}
_NOT_FOUND_CODES = {"NoSuchKey", "NotFound", "404"}


class AttachmentStore(Protocol):
    backend: str

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def exists(self, key: str) -> bool: ...
    async def delete(self, key: str) -> None: ...
    async def head(self, key: str) -> tuple[int, str] | None: ...
    def local_path(self, key: str) -> Path | None: ...
    async def presigned_get(
        self, key: str, filename: str, content_type: str, expires: int | None = None
    ) -> str | None: ...
    async def presigned_put(
        self, key: str, content_type: str, expires: int | None = None
    ) -> str | None: ...


def _disposition(filename: str, content_type: str) -> str:
    inline = content_type in _INLINE_TYPES
    return f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(filename, safe='')}"


class LocalAttachmentStore:
    backend = "local"

    def __init__(self, storage: Storage) -> None:
        self._storage = storage

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await asyncio.to_thread(self._storage.write, key, data)

    async def get(self, key: str) -> bytes:
        try:
            return await asyncio.to_thread(self._storage.read, key)
        except OSError as error:
            raise ApiError(404, "ATTACHMENT_FILE_MISSING", "附件文件不存在") from error

    async def exists(self, key: str) -> bool:
        return self._storage.exists(key)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._storage.delete, key)

    async def head(self, key: str) -> tuple[int, str] | None:
        path = self._storage.resolve(key)
        if not path.is_file():
            return None
        return path.stat().st_size, mimetypes.guess_type(path.name)[0] or "application/octet-stream"

    def local_path(self, key: str) -> Path | None:
        return self._storage.resolve(key)

    async def presigned_get(
        self, key: str, filename: str, content_type: str, expires: int | None = None
    ) -> str | None:
        return None

    async def presigned_put(
        self, key: str, content_type: str, expires: int | None = None
    ) -> str | None:
        return None


class S3AttachmentStore:
    backend = "s3"

    def __init__(self, settings: Settings) -> None:
        if not settings.s3_endpoint.strip():
            raise RuntimeError("STORAGE_BACKEND=s3 时必须配置 S3_ENDPOINT")
        if not settings.s3_access_key or not settings.s3_secret_key:
            raise RuntimeError("STORAGE_BACKEND=s3 时必须配置 S3_ACCESS_KEY / S3_SECRET_KEY")
        self.bucket = settings.s3_bucket.strip() or "personal-workspace"
        self.region = settings.s3_region.strip() or "us-east-1"
        self.default_expires = settings.s3_presign_expires
        style = "path" if settings.s3_force_path_style else "auto"
        config = Config(signature_version="s3v4", s3={"addressing_style": style})
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint.strip(),
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=self.region,
            config=config,
        )
        public = settings.s3_public_endpoint.strip() or settings.s3_endpoint.strip()
        self._public_client = (
            self._client
            if public == settings.s3_endpoint.strip()
            else boto3.client(
                "s3",
                endpoint_url=public,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=self.region,
                config=config,
            )
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code") or "")
            if code in _NOT_FOUND_CODES or "404" in code:
                try:
                    self._client.create_bucket(Bucket=self.bucket)
                    logger.info("已创建对象存储 bucket：%s", self.bucket)
                except (ClientError, BotoCoreError) as create_error:
                    logger.warning("创建 bucket 失败：%s", create_error)
            else:
                logger.warning("检查 bucket 失败：%s", error)
        except BotoCoreError as error:
            logger.warning("连接对象存储失败：%s", error)

    def _wrap(self, action, *, not_found: bool = False):
        try:
            return action()
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code") or "")
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if not_found and (code in _NOT_FOUND_CODES or status == 404):
                raise ApiError(404, "ATTACHMENT_FILE_MISSING", "附件文件不存在") from error
            raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error
        except BotoCoreError as error:
            raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await asyncio.to_thread(
            self._wrap,
            lambda: self._client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
            ),
        )

    async def get(self, key: str) -> bytes:
        def fetch() -> bytes:
            response = self._wrap(
                lambda: self._client.get_object(Bucket=self.bucket, Key=key), not_found=True
            )
            body = response.get("Body")
            return body.read() if body is not None else b""

        return await asyncio.to_thread(fetch)

    async def exists(self, key: str) -> bool:
        def check() -> bool:
            try:
                self._client.head_object(Bucket=self.bucket, Key=key)
                return True
            except ClientError as error:
                code = str(error.response.get("Error", {}).get("Code") or "")
                status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if code in _NOT_FOUND_CODES or status == 404:
                    return False
                raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error
            except BotoCoreError as error:
                raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error

        return await asyncio.to_thread(check)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(
            self._wrap,
            lambda: self._client.delete_object(Bucket=self.bucket, Key=key),
        )

    async def head(self, key: str) -> tuple[int, str] | None:
        def inspect() -> tuple[int, str] | None:
            try:
                response = self._client.head_object(Bucket=self.bucket, Key=key)
            except ClientError as error:
                code = str(error.response.get("Error", {}).get("Code") or "")
                status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if code in _NOT_FOUND_CODES or status == 404:
                    return None
                raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error
            except BotoCoreError as error:
                raise ApiError(502, "STORAGE_ERROR", f"对象存储操作失败：{error}") from error
            return (
                int(response.get("ContentLength") or 0),
                str(response.get("ContentType") or "application/octet-stream"),
            )

        return await asyncio.to_thread(inspect)

    def local_path(self, key: str) -> Path | None:
        return None

    async def presigned_get(
        self, key: str, filename: str, content_type: str, expires: int | None = None
    ) -> str | None:
        ttl = expires or self.default_expires

        def sign() -> str:
            return self._public_client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ResponseContentType": content_type,
                    "ResponseContentDisposition": _disposition(filename, content_type),
                },
                ExpiresIn=ttl,
            )

        try:
            return await asyncio.to_thread(sign)
        except BotoCoreError:
            return None

    async def presigned_put(
        self, key: str, content_type: str, expires: int | None = None
    ) -> str | None:
        ttl = expires or self.default_expires

        def sign() -> str:
            return self._public_client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=ttl,
            )

        try:
            return await asyncio.to_thread(sign)
        except BotoCoreError:
            return None


class HybridAttachmentStore:
    """新附件走对象存储，历史 uploads/ 前缀仍走本地磁盘。"""

    backend = "s3"

    def __init__(self, primary: S3AttachmentStore, local: LocalAttachmentStore) -> None:
        self._primary = primary
        self._local = local

    def _target(self, key: str):
        return self._local if key.startswith("uploads/") else self._primary

    async def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await self._target(key).put(key, data, content_type)

    async def get(self, key: str) -> bytes:
        return await self._target(key).get(key)

    async def exists(self, key: str) -> bool:
        return await self._target(key).exists(key)

    async def delete(self, key: str) -> None:
        await self._target(key).delete(key)

    async def head(self, key: str) -> tuple[int, str] | None:
        return await self._target(key).head(key)

    def local_path(self, key: str) -> Path | None:
        return self._local.local_path(key) if key.startswith("uploads/") else None

    async def presigned_get(
        self, key: str, filename: str, content_type: str, expires: int | None = None
    ) -> str | None:
        if key.startswith("uploads/"):
            return None
        return await self._primary.presigned_get(key, filename, content_type, expires)

    async def presigned_put(
        self, key: str, content_type: str, expires: int | None = None
    ) -> str | None:
        return await self._primary.presigned_put(key, content_type, expires)


def build_attachment_store(settings: Settings, storage: Storage) -> AttachmentStore:
    backend = (settings.storage_backend or "local").strip().lower()
    if backend == "s3":
        return HybridAttachmentStore(S3AttachmentStore(settings), LocalAttachmentStore(storage))
    if backend != "local":
        raise RuntimeError(f"未知的 STORAGE_BACKEND：{settings.storage_backend}")
    return LocalAttachmentStore(storage)
