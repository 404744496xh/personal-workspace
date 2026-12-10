"""应用入口。

本地启动：uv run uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import api_router, halo_proxy, pages_api
from app.api.errors import register_exception_handlers
from app.config import Settings, get_settings
from app.db import Database
from app.pages import ASSET_PREFIX, ui_dist_dir
from app.pages import router as pages_router
from app.services.storage import Storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if app.state.settings.auto_report_enabled:
        from app.services.scheduler import start

        scheduler = start(app.state.db)
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    await app.state.db.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="个人工作台", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings.database_url)
    app.state.storage = Storage(settings.data_dir)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(pages_api.router)
    app.include_router(pages_router)
    app.include_router(halo_proxy.router)

    # 直接托管插件的 Vite 构建产物，前端不需要改 base 路径
    assets = ui_dist_dir()
    if assets.is_dir():
        app.mount(ASSET_PREFIX, StaticFiles(directory=assets), name="assets")
    uploads = Path(settings.data_dir) / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=uploads), name="uploads")

    @app.get("/healthz", tags=["health"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
