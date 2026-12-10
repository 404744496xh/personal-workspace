import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  注册模型
from app.config import Settings
from app.db import Base, Database
from app.main import create_app

TOKEN = "test-token"
OWNER = "tester"
PREFIX = "/apis/api.workspace.halo.run/v1alpha1"


@pytest.fixture
async def app(tmp_path):
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        workspace_token=TOKEN,
        workspace_owner=OWNER,
        data_dir=str(tmp_path / "data"),
        auto_report_enabled=False,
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
