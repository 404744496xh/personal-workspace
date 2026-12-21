"""把 data/uploads/ 里的历史文件回填成附件元数据。

只补 workspace_attachments 的元数据和可检索文本，文件保持原位，旧 URL
（/uploads/<name>）继续可用。重复执行安全；不会改写笔记正文。

用法（在 server/ 下）：
    uv run python scripts/migrate_uploads.py --owner xiahan
    uv run python scripts/migrate_uploads.py --owner xiahan --dry-run
"""

import argparse
import asyncio
import sys
from pathlib import Path

# 脚本按路径执行时 sys.path[0] 是 scripts/，补上 server/ 才能 import app
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.core.db import Database  # noqa: E402
from app.core.object_store import build_attachment_store  # noqa: E402
from app.core.storage import Storage  # noqa: E402
from app.modules.attachments import service as attachments  # noqa: E402


async def _run(args: argparse.Namespace) -> None:
    settings = Settings()
    storage = Storage(args.data_dir or settings.data_dir)
    uploads = storage.resolve("uploads")
    files = [item for item in uploads.iterdir() if item.is_file()] if uploads.is_dir() else []
    if args.dry_run:
        print(f"待回填文件：{len(files)} 个（{uploads}）")
        return

    store = build_attachment_store(settings, storage)
    database = Database(args.database_url or settings.database_url)
    try:
        async with database.sessionmaker() as session:
            result = await attachments.backfill_legacy(
                session, args.owner or settings.workspace_owner, store
            )
    finally:
        await database.dispose()
    print(
        f"回填完成：indexed={result['indexed']} "
        f"skipped={result['skipped']} failed={result['failed']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="回填历史图片/附件元数据")
    parser.add_argument("--owner", help="归属用户名，默认 WORKSPACE_OWNER")
    parser.add_argument("--data-dir", help="数据目录，默认 WORKSPACE_DATA_DIR")
    parser.add_argument("--database-url", help="数据库地址，默认 DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写库")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
