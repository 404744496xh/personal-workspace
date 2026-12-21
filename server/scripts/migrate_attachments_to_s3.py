"""把本地 data/attachments/ 里的新附件同步到对象存储。

只处理 storage_key 以 attachments/ 开头的记录；旧 uploads/ 文件不动。
对象已存在则跳过，重复执行安全；不会改数据库里的 storage_key（key 不变）。

用法（在 server/ 下）：
    uv run python scripts/migrate_attachments_to_s3.py --dry-run
    uv run python scripts/migrate_attachments_to_s3.py
"""

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import Database  # noqa: E402
from app.core.errors import ApiError  # noqa: E402
from app.core.object_store import S3AttachmentStore  # noqa: E402
from app.core.storage import Storage  # noqa: E402
from app.modules.attachments.models import Attachment  # noqa: E402


async def _run(args: argparse.Namespace) -> None:
    settings = Settings()
    storage = Storage(args.data_dir or settings.data_dir)
    database = Database(args.database_url or settings.database_url)
    s3 = S3AttachmentStore(settings)
    uploaded = skipped = failed = 0
    try:
        async with database.sessionmaker() as session:
            rows = list(
                await session.scalars(
                    select(Attachment).where(Attachment.storage_key.like("attachments/%"))
                )
            )
            for row in rows:
                local = storage.resolve(row.storage_key)
                if not local.is_file():
                    skipped += 1
                    continue
                if await s3.exists(row.storage_key):
                    skipped += 1
                    continue
                if args.dry_run:
                    print(f"待上传：{row.storage_key}")
                    uploaded += 1
                    continue
                try:
                    await s3.put(row.storage_key, local.read_bytes(), row.content_type)
                    uploaded += 1
                except ApiError as error:
                    print(f"失败：{row.storage_key} {error.message}")
                    failed += 1
    finally:
        await database.dispose()
    label = "待上传" if args.dry_run else "已上传"
    print(f"{label} {uploaded}，跳过 {skipped}，失败 {failed}")


def main() -> None:
    parser = argparse.ArgumentParser(description="同步本地附件到对象存储")
    parser.add_argument("--data-dir", help="数据目录，默认 WORKSPACE_DATA_DIR")
    parser.add_argument("--database-url", help="数据库地址，默认 DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true", help="只列出，不上传")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
