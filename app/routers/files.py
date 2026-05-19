from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.errors import AppError, ErrorCode
from app.schemas.common import ApiResponse
from app.schemas.file import FileInfo, FileUploadResponse
from app.services import file as file_service
from app.services import storage
from app.services.task import update_task_status

router = APIRouter()


@router.post("/tasks/{task_id}/files")
async def upload_files(
    task_id: str,
    voucher: UploadFile | None = File(None),
    attachments: list[UploadFile] = File(default=[]),
    file_metadata: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    uploader = None
    if file_metadata:
        meta = json.loads(file_metadata)
        uploader = meta.get("uploader")

    voucher_info = None
    if voucher is not None:
        content = await voucher.read()
        f = await file_service.save_voucher_file(
            db, task_id, voucher.filename or "voucher", content,
            voucher.content_type, uploader,
        )
        voucher_info = FileInfo(
            file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
            file_size=len(content), mime_type=f.mime_type,
        )
    else:
        raise AppError(ErrorCode.VOUCHER_FILE_MISSING, "缺少记账凭证文件", 400)

    attachment_infos: list[FileInfo] = []
    for att in attachments:
        content = await att.read()
        f = await file_service.save_attachment_file(
            db, task_id, att.filename or "attachment", content,
            att.content_type, uploader,
        )
        attachment_infos.append(FileInfo(
            file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
            file_size=len(content), mime_type=f.mime_type,
        ))

    if not attachment_infos:
        raise AppError(ErrorCode.ATTACHMENT_FILE_MISSING, "缺少附件文件", 400)

    await update_task_status(db, task_id, "files_uploaded")

    return ApiResponse.ok(FileUploadResponse(
        task_id=task_id,
        status="files_uploaded",
        voucher_file=voucher_info,
        attachment_files=attachment_infos,
    ))


@router.get("/tasks/{task_id}/files/{file_id}/download")
async def download_file(
    task_id: str,
    file_id: str,
    variant: str = "original",
    db: AsyncSession = Depends(get_db),
):
    f = await file_service.get_file(db, file_id)
    abs_path = storage.get_abs_path(f.file_path)
    if not abs_path.exists():
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "文件物理路径不存在", 404, {"file_id": file_id})
    return FileResponse(
        path=str(abs_path),
        filename=f.file_name,
        media_type=f.mime_type or "application/octet-stream",
    )
