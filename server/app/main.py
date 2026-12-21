"""应用入口。

本地启动：uv run uvicorn app.main:app --reload
"""

import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core import audit, metrics
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.deps import Identity, current_identity
from app.core.errors import register_exception_handlers
from app.core.object_store import build_attachment_store
from app.core.openapi import API_DESCRIPTION, OPENAPI_TAGS, install_openapi
from app.core.storage import Storage
from app.modules.admin import page as admin_page
from app.modules.admin import router as admin_api
from app.modules.attachments import router as attachments_api
from app.pages import ASSET_PREFIX, ui_dist_dir
from app.pages import router as pages_router
from app.router import api_router
from app.router import pages_router as api_pages_router

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    worker_task = None
    if app.state.settings.worker_enabled:
        from app.modules.jobs import runner as job_runner

        worker_task = asyncio.create_task(
            job_runner.worker_loop(
                app.state.db,
                poll_seconds=app.state.settings.worker_poll_seconds,
            )
        )
    if app.state.settings.auto_report_enabled:
        from app.modules.jobs.scheduler import start

        scheduler = start(app.state.db, app.state.settings.data_dir)
        app.state.scheduler = scheduler
    yield
    if worker_task is not None:
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass
    if scheduler is not None:
        scheduler.shutdown(wait=False)
        app.state.scheduler = None
    await app.state.db.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    # 应用自己的日志（调度器、备份等）默认不会输出，这里补一个根 handler
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    settings = settings or get_settings()
    app = FastAPI(
        title="个人工作台 API",
        version="0.1.0",
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        swagger_ui_parameters={
            "docExpansion": "none",
            "defaultModelsExpandDepth": 1,
            "defaultModelExpandDepth": 1,
            "displayRequestDuration": True,
            "filter": True,
            "persistAuthorization": True,
        },
        lifespan=lifespan,
    )
    app.state.settings = settings
    audit.configure(Path(settings.data_dir) / "logs")
    app.state.db = Database(settings.database_url)
    app.state.storage = Storage(settings.data_dir)
    app.state.attachment_store = build_attachment_store(settings, app.state.storage)
    app.state.started_at = time.time()
    app.state.scheduler = None
    metrics.reset()
    # 内置技能从磁盘读取，不落库；列表/详情对所有账号只读可见
    from app.modules.skills import builtin as builtin_skills

    builtin_skills.configure(settings)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(api_pages_router)
    app.include_router(pages_router)
    # 附件和旧图片的 URL 在笔记正文里是不带 API 前缀的，单独挂在根路径
    app.include_router(attachments_api.media_router)
    app.include_router(admin_api.router)
    app.include_router(admin_page.router)
    install_openapi(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if REQUEST_ID_PATTERN.fullmatch(incoming) else uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.perf_counter()
        status = 500
        response = None
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", None) or "-"
            metrics.record(request.method, route, status, time.perf_counter() - started)
            if response is not None:
                response.headers["X-Request-ID"] = request_id

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics(
        identity: Identity = Depends(current_identity),
    ) -> PlainTextResponse:
        if not identity.is_admin:
            return PlainTextResponse("forbidden\n", status_code=403)
        return PlainTextResponse(metrics.render())

    @app.middleware("http")
    async def audit_requests(request: Request, call_next):
        if not audit.should_log(request.url.path):
            return await call_next(request)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            audit.record(
                method=request.method,
                path=request.url.path,
                query=request.url.query,
                status=status,
                duration_ms=audit.elapsed_ms(started),
                username=getattr(request.state, "username", "-") or "-",
                ip=request.client.host if request.client else "-",
                user_agent=request.headers.get("user-agent", ""),
            )

    # 直接托管插件的 Vite 构建产物，前端不需要改 base 路径
    assets = ui_dist_dir()
    if assets.is_dir():
        app.mount(ASSET_PREFIX, StaticFiles(directory=assets), name="assets")
    # 旧图片仍放在 uploads/，但改由带鉴权的 /uploads/{name} 路由读取；
    # 新附件走 data/attachments/ 内容寻址存储。
    (Path(settings.data_dir) / "uploads").mkdir(parents=True, exist_ok=True)

    @app.get("/healthz", tags=["health"], response_model=None, summary="服务健康检查")
    async def healthz(request: Request):
        """执行数据库 `SELECT 1`。

        数据库可用时返回 `{"status": "ok"}`；不可用时返回 503 `{"status": "degraded"}`。
        该接口不需要认证，供探针与负载均衡使用。
        """
        try:
            async with request.app.state.db.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - 健康检查只报告状态，不抛 500
            return JSONResponse(status_code=503, content={"status": "degraded"})
        return {"status": "ok"}

    return app


app = create_app()
