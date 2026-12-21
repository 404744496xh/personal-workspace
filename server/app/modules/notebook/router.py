from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import (
    current_owner,
    get_attachment_store,
    get_storage,
    require_confirm,
)
from app.core.object_store import AttachmentStore
from app.core.storage import Storage
from app.modules.notebook import service as notebook
from app.modules.notebook import transfer
from app.modules.notebook.schemas import (
    NotebookFolderCreateRequest,
    NotebookFolderUpdateRequest,
    NotebookFolderView,
    NotebookImportResult,
    NotebookItemMoveRequest,
    NotebookItemPlacementView,
    NotebookTreeView,
)
from app.modules.notebook.views import folder_view

router = APIRouter(prefix="/notebook", tags=["notebook"])


@router.get("/tree", response_model=NotebookTreeView, summary="获取学习笔记文件夹树")
async def get_tree(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NotebookTreeView:
    """返回扁平结构 `{folders, items}`：`folders` 为文件夹（id/title/parentId/position），`items` 为学习笔记与学习图（kind/name/title/folderId/摘要/摘录/更新时间）。"""
    return await notebook.tree_payload(session, owner)


@router.post("/folders", response_model=NotebookFolderView, summary="新建学习笔记文件夹")
async def create_folder(
    payload: NotebookFolderCreateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NotebookFolderView:
    """请求体 `{title, parentId?}`；`title` 最长 100。同父级下重名返回 400。"""
    return folder_view(await notebook.create_folder(session, owner, payload))


@router.put("/folders/{folder_id}", response_model=NotebookFolderView, summary="重命名或移动文件夹")
async def update_folder(
    folder_id: str,
    payload: NotebookFolderUpdateRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NotebookFolderView:
    """局部更新 `{title?, parentId?}`；禁止把文件夹移入自身或子孙节点。"""
    return folder_view(await notebook.update_folder(session, owner, folder_id, payload))


@router.delete("/folders/{folder_id}", status_code=204, summary="删除文件夹")
async def delete_folder(
    folder_id: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
):
    """删除文件夹及其子文件夹；其中的学习笔记与学习图自动移到被删文件夹的上一级，不删除内容。需要 `?confirm=true`。"""
    await notebook.delete_folder(session, owner, folder_id)
    return None


@router.put("/items/{kind}/{name}", response_model=NotebookItemPlacementView, summary="移动学习笔记 / 学习图")
async def move_item(
    kind: str,
    name: str,
    payload: NotebookItemMoveRequest,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> NotebookItemPlacementView:
    """`kind` 为 `note` 或 `diagram`，`name` 为条目 name；body `{folderId}`，传 `null` 移回根目录；非 `study` 条目返回 400。"""
    return await notebook.move_item(session, owner, kind, name, payload.folder_id)


@router.get("/export", summary="导出全部学习内容")
async def export_notebook(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> Response:
    """导出当前用户全部学习内容 ZIP：保留文件夹结构（含空文件夹）、`.md`、`.excalidraw` 与引用图片；Markdown 图片改为相对链接，图引用指向导出文件名。"""
    filename, payload = await transfer.export_zip(session, owner, storage, store)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": transfer.content_disposition(filename)},
    )


@router.get("/export/{kind}/{name}", summary="导出单个学习笔记 / 学习图")
async def export_notebook_item(
    kind: str,
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> Response:
    """`kind=note` 返回 Markdown（引用图片内联为 data URI），`kind=diagram` 返回 `.excalidraw` 文件。"""
    filename, media_type, payload = await transfer.export_item(
        session, owner, kind, name, storage, store
    )
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": transfer.content_disposition(filename)},
    )


@router.post("/import", response_model=NotebookImportResult, summary="导入学习笔记")
async def import_notebook(
    file: UploadFile = File(...),
    folder_id: str | None = Query(default=None, alias="folderId", description="导入到的目标文件夹 id；不传时导入根目录"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> NotebookImportResult:
    """multipart 字段 `file`，支持 `.md` / `.markdown` / `.excalidraw` / `.zip`；可选查询参数 `folderId` 指定目标文件夹。ZIP 还原文件夹树并把引用图片转存为附件、改写引用；返回各项导入 / 忽略计数与警告。"""
    payload = await file.read(transfer.MAX_IMPORT_BYTES + 1)
    return await transfer.import_file(
        session,
        owner,
        file.filename or "import",
        payload,
        folder_id=folder_id,
        storage=storage,
        store=store,
    )
