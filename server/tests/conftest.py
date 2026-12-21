import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.pool import StaticPool

# 本地 .env 可能启用了 S3，测试默认走本地存储；必须在导入 app.main 前设置
os.environ["STORAGE_BACKEND"] = "local"

import app.models  # noqa: F401  注册模型, E402
from app.core.config import Settings  # noqa: E402
from app.core.db import Base, Database  # noqa: E402
from app.main import create_app  # noqa: E402

TOKEN = "test-token"
OWNER = "tester"
PREFIX = "/api/v1"


@pytest.fixture
async def app(tmp_path):
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        workspace_token=TOKEN,
        workspace_owner=OWNER,
        data_dir=str(tmp_path / "data"),
        storage_backend="local",
        auto_report_enabled=False,
        # 内置技能单独用临时目录测试，其余用例保持空工作台断言
        builtin_skills_enabled=False,
        worker_enabled=False,
    )
    application = create_app(settings)
    # 内存 SQLite 必须复用同一个连接，否则每个连接看到的是不同的空库
    await application.state.db.dispose()
    application.state.db = Database("sqlite+aiosqlite://", poolclass=StaticPool)
    async with application.state.db.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield application
    await application.state.db.dispose()


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Authorization": f"Bearer {TOKEN}"},
    ) as test_client:
        yield test_client


@pytest.fixture
async def anon_client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client
