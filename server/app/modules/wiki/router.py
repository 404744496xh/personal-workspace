"""项目架构页接口：列表、详情、覆盖保存、删除、原始 HTML、服务端生成。"""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import current_owner, require_confirm
from app.core.errors import ApiError
from app.modules.projects.models import Project
from app.modules.settings import service as settings_service
from app.modules.wiki import jobs as wiki_jobs
from app.modules.wiki import repo_wiki
from app.modules.wiki import service as wiki
from app.modules.wiki.schemas import (
    WikiGenerateRequest,
    WikiJobView,
    WikiPageSummaryView,
    WikiPageUpsertRequest,
    WikiPageView,
    WikiStatusView,
)

router = APIRouter(prefix="/projects/{project}/wiki", tags=["wiki"])


@router.post("/generate", response_model=WikiJobView, summary="入队生成项目 Wiki")
async def generate_wiki(
    project: str,
    payload: WikiGenerateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiJobView:
    """校验项目仓库 `localPath` 与 AI 配置后创建后台任务并返回任务快照。body `{repoId?, scope?, mode?}`：`scope` 可选 `all|diagrams|docs|flows|overview|states`，`mode` 可选 `full`（默认）或 `incremental`；增量模式会对比仓库 HEAD 与已生成版本，只重建受影响业务域，必要时自动回退全量。"""
    row = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project)
    )
    if row is None:
        raise ApiError.not_found()
    repo = repo_wiki.pick_repo(row, payload.repo_id)
    if not (repo.get("localPath") or "").strip():
        raise ApiError.bad_request("项目仓库没有配置本地文件夹")
    current = await settings_service.get_settings(session, owner)
    client = settings_service.ai_client_for(current, "wiki", get_settings())
    if not client.configured:
        raise ApiError(503, "AI_UNAVAILABLE", "请先在设置里配置 AI 接口（Base URL、模型、API Key）")
    repo_wiki.archify_dir()

    job = await wiki_jobs.start(
        session,
        owner,
        project,
        str(repo.get("id") or "") or None,
        payload.scope,
        payload.mode,
    )
    return WikiJobView(**wiki_jobs.snapshot(job))


@router.get("/jobs/latest", response_model=WikiJobView | None, summary="查询最近一次 Wiki 任务")
async def latest_wiki_job(
    project: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiJobView | None:
    """返回该项目最近一次生成任务的快照；从未生成时返回 `null`。"""
    job = await wiki_jobs.latest_job(session, owner, project)
    return WikiJobView(**wiki_jobs.snapshot(job)) if job else None


@router.get("/jobs/{job_id}", response_model=WikiJobView, summary="查询 Wiki 任务状态")
async def wiki_job_status(
    project: str,
    job_id: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiJobView:
    """按 `jobId` 返回任务进度快照：`status` 为 `queued|running|done|failed|cancelled`，并带 `stage/done/total/current/pages`，供前端轮询。"""
    job = await wiki_jobs.get_job(session, owner, job_id)
    if job is None or job.subject != project:
        raise ApiError.not_found()
    return WikiJobView(**wiki_jobs.snapshot(job))


@router.post("/jobs/{job_id}/cancel", response_model=WikiJobView, summary="中断 Wiki 任务")
async def cancel_wiki_job(
    project: str,
    job_id: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiJobView:
    """把排队中或运行中的任务标记为 `cancelled`；运行中的 worker 会轮询并中止生成协程，不记为失败也不重试。"""
    job = await wiki_jobs.cancel_job(session, owner, project, job_id)
    if job is None:
        raise ApiError.not_found()
    return WikiJobView(**wiki_jobs.snapshot(job))


@router.post("/jobs/{job_id}/retry-failed", response_model=WikiJobView, summary="仅重试失败页面")
async def retry_failed_wiki_job(
    project: str,
    job_id: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiJobView:
    """对已结束且包含失败页面的任务，复用本轮规划只重新生成失败页，创建新的任务记录。任务未结束或没有失败页返回 400。"""
    row = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project)
    )
    if row is None:
        raise ApiError.not_found()
    source = await wiki_jobs.get_job(session, owner, job_id)
    if source is None or source.subject != project:
        raise ApiError.not_found()
    if source.status not in {"done", "failed"}:
        raise ApiError.bad_request("任务尚未结束，不能重试失败页")
    result = source.result if isinstance(source.result, dict) else {}
    pages = result.get("pages")
    if not isinstance(pages, list):
        progress = source.progress if isinstance(source.progress, dict) else {}
        pages = progress.get("pages") or []
    failed = [
        item
        for item in pages
        if isinstance(item, dict) and item.get("status") == "failed" and item.get("slug")
    ]
    if not failed:
        raise ApiError.bad_request("该任务没有失败页面")
    repo_id = (source.payload or {}).get("repo_id")
    repo = repo_wiki.pick_repo(row, repo_id)
    if not (repo.get("localPath") or "").strip():
        raise ApiError.bad_request("项目仓库没有配置本地文件夹")
    current = await settings_service.get_settings(session, owner)
    client = settings_service.ai_client_for(current, "wiki", get_settings())
    if not client.configured:
        raise ApiError(503, "AI_UNAVAILABLE", "请先在设置里配置 AI 接口（Base URL、模型、API Key）")
    job = await wiki_jobs.start_retry(
        session,
        owner,
        project,
        str(repo.get("id") or "") or None,
        source,
        failed,
    )
    return WikiJobView(**wiki_jobs.snapshot(job))


@router.get("/status", response_model=WikiStatusView, summary="对比仓库与 Wiki 状态")
async def wiki_status(
    project: str,
    repo: str | None = Query(default=None, description="项目仓库 id；不传时使用首个配置了 localPath 的仓库"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiStatusView:
    """返回 `{project, repo, currentRevision, wikiRevision, stale, dirty, changedFiles, changedCount, reason, hasPages, pageCount}`，用于判断是否需要重新生成；可用 `repo` 指定仓库。"""
    data = await repo_wiki.status(session, owner, project, repo)
    return WikiStatusView(**data)


@router.get("", response_model=list[WikiPageSummaryView], summary="查询项目 Wiki 页面列表")
async def list_wiki_pages(
    project: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[WikiPageSummaryView]:
    """返回项目下全部架构图 / 流程图 / 状态图与说明文档页的摘要，含 kind、模块、仓储与版本信息。"""
    rows = await wiki.list_pages(session, owner, project)
    return [WikiPageSummaryView(**wiki.page_summary(row)) for row in rows]


@router.get("/{slug}", response_model=WikiPageView, summary="查询 Wiki 页面详情")
async def get_wiki_page(
    project: str,
    slug: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiPageView:
    """按 `slug` 返回单页详情（含 HTML 正文、kind、模块、生成时间与更新时间）。"""
    page = await wiki.get_page(session, owner, project, slug)
    return WikiPageView(**wiki.page_detail(page))


@router.get("/{slug}/raw", summary="读取 Wiki 页面原始 HTML")
async def get_wiki_page_raw(
    project: str,
    slug: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """返回可直接嵌入 iframe 的完整 HTML（带安全响应头与 CSP）：只允许内联样式 / 脚本与 data / blob 图片，不加载外部资源；并注入 iframe 高度同步与演示模式脚本。"""
    page = await wiki.get_page(session, owner, project, slug)
    content = page.html or ""
    # 旧文档页没有报高脚本：补一段，让前端能把文档和图拼在同一页滚动
    if slug.startswith("doc-") and "wiki-doc-height" not in content:
        snippet = (
            "<script>(function(){function send(){window.parent.postMessage("
            "{type:'wiki-doc-height',height:Math.ceil(document.documentElement.scrollHeight)},'*');}"
            "window.addEventListener('load',send);"
            "if(window.ResizeObserver){new ResizeObserver(send).observe(document.body);}"
            "setTimeout(send,100);})();</script>"
        )
        content = content.replace("</body>", snippet + "</body>") if "</body>" in content else content + snippet
    if not slug.startswith("doc-") and "wiki-present" not in content:
        # 图页增强：
        # 1) 演示模式（data-present）通知父页面，把 iframe 撑成全屏；
        # 2) 放大后滚轮平移，Ctrl/捏合滚轮缩放（archify 自身没有 wheel 监听，present 模式又禁用了页面滚动）；
        # 3) 父页面 Esc 时通过消息退出演示。
        snippet = (
            "<script>(function(){"
            "var last=null;"
            "function send(){var on=document.documentElement.getAttribute('data-present')==='true';"
            "if(on!==last){last=on;window.parent.postMessage({type:'wiki-present',active:on},'*');}}"
            "try{new MutationObserver(send).observe(document.documentElement,"
            "{attributes:true,attributeFilter:['data-present']});}catch(e){}send();"
            "window.addEventListener('message',function(e){var d=e.data||{};"
            "if(d.type==='wiki-exit-present'&&window.Archify&&Archify.presentation&&"
            "Archify.presentation.active&&Archify.presentation.active()){"
            "try{Archify.presentation.exit();}catch(_){}}});"
            "function bindWheel(){var container=document.querySelector('.diagram-container');"
            "if(!container||container.__wikiWheel)return;container.__wikiWheel=true;"
            "function fire(type,x,y){var ev;try{ev=new PointerEvent(type,"
            "{bubbles:true,cancelable:true,clientX:x,clientY:y,button:0,pointerId:991,pointerType:'mouse'});}"
            "catch(e){ev=new MouseEvent(type,{bubbles:true,cancelable:true,clientX:x,clientY:y,button:0});}"
            "container.dispatchEvent(ev);}"
            "container.addEventListener('wheel',function(event){"
            "var view=window.Archify&&Archify.view;"
            "if(event.ctrlKey||event.metaKey){if(!view)return;event.preventDefault();"
            "if(event.deltaY<0){if(view.zoomIn)view.zoomIn();}else if(view.zoomOut)view.zoomOut();return;}"
            "var state=view&&typeof view.state==='function'?view.state():null;"
            "if(!state||state.scale<=1)return;event.preventDefault();"
            "var dx=event.deltaX||0,dy=event.deltaY||0;"
            "if(event.shiftKey&&dx===0){dx=dy;dy=0;}"
            "var rect=container.getBoundingClientRect();"
            "var cx=rect.left+rect.width/2,cy=rect.top+rect.height/2;"
            "fire('pointerdown',cx,cy);fire('pointermove',cx-dx,cy-dy);fire('pointerup',cx-dx,cy-dy);"
            "},{passive:false});}"
            "if(document.readyState==='loading'){document.addEventListener('DOMContentLoaded',bindWheel);}"
            "else{bindWheel();}"
            "})();</script>"
        )
        content = content.replace("</body>", snippet + "</body>") if "</body>" in content else content + snippet
    if 'class="page-feedback' in content and "wiki-hide-brand" not in content:
        # 隐藏 archify 底部的品牌/Star/反馈栏
        style = (
            '<style id="wiki-hide-brand">'
            "footer.page-feedback, .page-feedback{display:none !important}"
            "</style>"
        )
        content = content.replace("</head>", style + "</head>") if "</head>" in content else style + content
    return Response(
        content=content,
        media_type="text/html; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            # 生成的 HTML 自带全部资源；禁止它再去加载外部脚本
            "Content-Security-Policy": (
                "default-src 'none'; img-src data: blob:; "
                "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "font-src data:"
            ),
        },
    )


@router.put("/{slug}", response_model=WikiPageSummaryView, summary="覆盖保存 Wiki 页面")
async def save_wiki_page(
    project: str,
    slug: str,
    payload: WikiPageUpsertRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> WikiPageSummaryView:
    """手动创建或覆盖一页 Wiki 内容；`title` 与 `html` 必填（html 上限 4MB），`kind` 默认 `module`，可选 `overview/domain/flow/state/module/data/schema`。"""
    page = await wiki.save_page(session, owner, project, slug, payload)
    return WikiPageSummaryView(**wiki.page_summary(page))


@router.delete("/{slug}", status_code=204, summary="删除 Wiki 页面")
async def delete_wiki_page(
    project: str,
    slug: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """删除指定 `slug` 的页面，需要 `?confirm=true`。"""
    await wiki.delete_page(session, owner, project, slug)
    return Response(status_code=204)
