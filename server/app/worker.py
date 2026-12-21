"""独立 worker 进程。

    uv run python -m app.worker            # 常驻，处理 Wiki 生成等异步任务
    uv run python -m app.worker --once     # 处理一个任务后退出，适合 cron/调试

多实例部署时把应用的 WORKER_ENABLED 设为 false，只让独立 worker 抢任务。
"""

import argparse
import asyncio
import logging
import sys

from app.core.config import get_settings
from app.core.db import Database
from app.modules.jobs import runner as job_runner


async def _run(once: bool) -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        await job_runner.worker_loop(
            database,
            poll_seconds=settings.worker_poll_seconds,
            once=once,
        )
    finally:
        await database.dispose()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="个人工作台异步任务 worker")
    parser.add_argument("--once", action="store_true", help="处理一个任务后退出")
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.once))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
