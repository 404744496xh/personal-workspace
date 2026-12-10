from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_owner, get_storage
from app.api.errors import ApiError
from app.db import get_session
from app.schemas.misc import BackupCounts
from app.services import backup
from app.services.storage import Storage

router = APIRouter(prefix="/backup", tags=["backup"])

MAX_BACKUP_BYTES = 512 * 1024 * 1024


@router.get("")
async def export_backup(
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    payload = await backup.export_zip(session, owner, storage)
    filename = backup.backup_filename()
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("", response_model=BackupCounts)
async def import_backup(
    file: UploadFile = File(...),
    replace: bool = Query(default=False),
    owner: str = Depends(current_owner),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> BackupCounts:
    payload = await file.read(MAX_BACKUP_BYTES + 1)
    if len(payload) > MAX_BACKUP_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
    if not payload:
        raise ApiError.bad_request("请求体为空")
    counts = await backup.import_zip(session, owner, payload, replace, storage)
    return BackupCounts(**counts)
