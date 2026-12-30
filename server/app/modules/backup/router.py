from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import current_owner, get_attachment_store, get_storage, require_confirm
from app.core.errors import ApiError
from app.core.object_store import AttachmentStore
from app.core.storage import Storage
from app.modules.backup import local_folders
from app.modules.backup import service as backup
from app.modules.backup.schemas import BackupCounts, BackupSnapshotView
from app.modules.notebook import transfer as notebook_transfer
from app.modules.projects.models import Project

router = APIRouter(prefix="/backup", tags=["backup"])

MAX_BACKUP_BYTES = 512 * 1024 * 1024


@router.get("", summary="导出备份 ZIP")
async def export_backup(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> Response:
    """导出当前用户数据为 ZIP（`manifest.json` + `data.ndjson` + `attachments/`）；默认不包含关联的本地文件夹。响应为 `application/zip`。"""
    payload = await backup.export_zip(session, owner, storage, store)
    filename = backup.backup_filename()
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("", response_model=BackupCounts, summary="导入备份 ZIP")
async def import_backup(
    file: UploadFile = File(...),
    replace: bool = Query(default=False, description="为 true 时先清空当前用户数据再导入"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> BackupCounts:
    """multipart 字段 `file`（最大 512MB）；`replace=true` 时先自动创建一份 `PRE_RESTORE` 快照，再清空当前用户数据并导入。若 ZIP 含 `local_folders.json`，项目本地文件夹会解压到数据目录 `imported-repos/` 并关联回项目仓库 `localPath`，笔记本地文件夹还原为笔记页云端文件夹；返回各类数据导入计数。"""
    payload = await file.read(MAX_BACKUP_BYTES + 1)
    if len(payload) > MAX_BACKUP_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    if not payload:
        raise ApiError.bad_request("请求体为空")
    counts = await backup.import_zip(session, owner, payload, replace, storage, store)
    return BackupCounts(**counts)


@router.get("/snapshots", response_model=list[BackupSnapshotView], summary="查询备份快照列表")
async def list_backup_snapshots(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
) -> list[BackupSnapshotView]:
    """返回当前用户的服务器端备份快照（手动 / 自动 / 恢复前），按创建时间倒序。"""
    rows = await backup.list_snapshots(session, owner)
    return [backup.snapshot_view(row) for row in rows]


@router.post("/snapshots", response_model=BackupSnapshotView, summary="立即创建备份快照")
async def create_backup_snapshot(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> BackupSnapshotView:
    """创建一份 `MANUAL` 类型备份，ZIP 保存到数据目录 `backups/`，返回快照信息。"""
    snapshot = await backup.create_snapshot(session, owner, storage, "MANUAL", store)
    return backup.snapshot_view(snapshot)


@router.get("/snapshots/{name}/download", summary="下载备份快照")
async def download_backup_snapshot(
    name: str,
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    """下载指定快照名称对应的备份 ZIP 文件。"""
    snapshot = await backup.get_snapshot(session, owner, name)
    payload = backup.read_snapshot(storage, snapshot)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{snapshot.filename}"'
        },
    )


@router.post("/snapshots/{name}/restore", response_model=BackupCounts, summary="从备份快照恢复")
async def restore_backup_snapshot(
    name: str,
    replace: bool = Query(default=True, description="是否覆盖当前用户现有数据"),
    backup_first: bool = Query(default=True, alias="backupFirst", description="恢复前是否先创建一份 PRE_RESTORE 备份"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> BackupCounts:
    """恢复指定快照；`replace` 默认 `true`（覆盖现有数据），`backupFirst` 默认 `true`（恢复前先创建一份 `PRE_RESTORE` 备份）。返回导入计数。"""
    counts = await backup.restore_snapshot(
        session,
        owner,
        name,
        storage,
        replace=replace,
        backup_first=backup_first,
        store=store,
    )
    return BackupCounts(**counts)


@router.delete("/snapshots/{name}", status_code=204, summary="删除备份快照")
async def delete_backup_snapshot(
    name: str,
    _: None = Depends(require_confirm),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
):
    """删除快照记录与对应 ZIP 文件，需要 `?confirm=true`。"""
    await backup.delete_snapshot(session, owner, name, storage)
    return None


@router.post("/export", summary="导出含本地文件夹的备份")
async def export_backup_with_local_folders(
    notebook_folder: str | None = Form(default=None, alias="notebookFolder", description="笔记页本地文件夹名称"),
    local_files: list[UploadFile] | None = File(default=None, alias="localFiles", description="笔记页关联本地文件夹中的文件（filename 为相对路径）"),
    include_project_folders: bool = Form(default=True, alias="includeProjectFolders", description="是否读取项目仓库 localPath 打包本地文件夹"),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    store: AttachmentStore = Depends(get_attachment_store),
) -> Response:
    """multipart 导出：`includeProjectFolders`（默认 `true`）读取项目仓库 `localPath` 完整打包项目文件（含 `.git`，只跳过依赖与构建产物目录）；`notebookFolder` 与多个 `localFiles` 打包笔记页关联的本地文件夹（只保留笔记、图与引用图片）。响应头 `X-Local-Folders` / `X-Local-Folders-Skipped` 报告打包与跳过数量。"""
    archives: list[dict] = []
    skipped = 0
    if include_project_folders:
        projects = list(
            await session.scalars(
                select(Project)
                .where(Project.owner == owner)
                .order_by(Project.created_at.asc())
            )
        )
        for project in projects:
            repos = [
                item
                for item in (project.repos or [])
                if isinstance(item, dict) and str(item.get("localPath") or "").strip()
            ]
            if not repos:
                continue
            project_title = project.title or project.name
            for repo in repos:
                root = Path(str(repo.get("localPath") or "").strip()).expanduser()
                if not root.is_dir():
                    skipped += 1
                    continue
                try:
                    files, dir_skipped = local_folders.collect_project_files(root)
                except OSError:
                    skipped += 1
                    continue
                skipped += dir_skipped
                if not files:
                    continue
                subfolder = None
                if len(repos) > 1:
                    subfolder = str(repo.get("name") or "").strip() or root.name
                packed = local_folders.pack_project_folder(files)
                if packed is None:
                    skipped += 1
                    continue
                label = f"{project_title} / {subfolder}" if subfolder else project_title
                archives.append(
                    {
                        "kind": "project",
                        "name": label,
                        "data": packed,
                        "project": project.name,
                        "projectTitle": project_title,
                        "repoId": str(repo.get("id") or "").strip(),
                    }
                )
    uploaded_items: list[tuple[str, bytes]] = []
    for upload in local_files or []:
        data = await upload.read(notebook_transfer.MAX_ATTACHMENT_BYTES + 1)
        uploaded_items.append((upload.filename or "", data))
    if uploaded_items:
        packed = notebook_transfer.pack_uploaded_local_folder(
            (notebook_folder or "").strip() or "本地文件夹", uploaded_items
        )
        if packed is not None:
            archives.append(
                {
                    "kind": "notebook",
                    "name": (notebook_folder or "").strip() or "本地文件夹",
                    "data": packed,
                }
            )
        else:
            skipped += 1
    payload = await backup.export_zip(session, owner, storage, store, local_folders=archives)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{backup.backup_filename()}"',
            "X-Local-Folders": str(len(archives)),
            "X-Local-Folders-Skipped": str(skipped),
        },
    )
