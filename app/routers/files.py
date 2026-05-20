from __future__ import annotations

import json
from json import JSONDecodeError

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.errors import AppError, ErrorCode
from app.schemas.common import ApiResponse
from app.schemas.file import FileInfo, FileUploadResponse
from app.services import file as file_service
from app.services import storage
from app.services import task as task_service
from app.services.task import update_task_status

router = APIRouter()


@router.get("/tasks/{task_id}/files")
async def list_task_files(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    files = await file_service.get_task_files(db, task_id)
    return ApiResponse.ok({
        "items": [
            {
                "id": f.id,
                "role": f.role,
                "file_name": f.file_name,
                "file_hash": f.file_hash,
                "mime_type": f.mime_type,
                "page_count": f.page_count,
                "created_at": f.created_at,
            }
            for f in files
        ],
        "total": len(files),
    })


@router.post("/tasks/{task_id}/files")
async def upload_files(
    task_id: str,
    voucher: UploadFile | None = File(None),
    vouchers: list[UploadFile] = File(default=[]),
    attachments: list[UploadFile] = File(default=[]),
    file_metadata: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    uploader = None
    saved_paths: list[str] = []
    if file_metadata:
        try:
            meta = json.loads(file_metadata)
        except JSONDecodeError as e:
            raise AppError(
                ErrorCode.INVALID_JSON,
                "file_metadata 必须是合法 JSON",
                400,
                {"error": str(e)},
            ) from e
        uploader = meta.get("uploader")

    try:
        voucher_uploads: list[UploadFile] = []
        if voucher is not None:
            voucher_uploads.append(voucher)
        voucher_uploads.extend(vouchers)

        if not voucher_uploads:
            raise AppError(ErrorCode.VOUCHER_FILE_MISSING, "缺少记账凭证文件", 400)

        voucher_infos: list[FileInfo] = []
        for voucher_file in voucher_uploads:
            content = await voucher_file.read()
            f = await file_service.save_voucher_file(
                db, task_id, voucher_file.filename or "voucher", content,
                voucher_file.content_type, uploader,
            )
            saved_paths.append(f.file_path)
            voucher_infos.append(FileInfo(
                file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
                file_size=len(content), mime_type=f.mime_type,
            ))

        attachment_infos: list[FileInfo] = []
        for att in attachments:
            content = await att.read()
            f = await file_service.save_attachment_file(
                db, task_id, att.filename or "attachment", content,
                att.content_type, uploader,
            )
            saved_paths.append(f.file_path)
            attachment_infos.append(FileInfo(
                file_id=f.id, file_name=f.file_name, file_hash=f.file_hash,
                file_size=len(content), mime_type=f.mime_type,
            ))

        if not attachment_infos:
            raise AppError(ErrorCode.ATTACHMENT_FILE_MISSING, "缺少附件文件", 400)
    except Exception:
        for path in saved_paths:
            storage.delete_relative_file(path)
        raise

    await update_task_status(db, task_id, "files_uploaded")

    return ApiResponse.ok(FileUploadResponse(
        task_id=task_id,
        status="files_uploaded",
        voucher_files=voucher_infos,
        attachment_files=attachment_infos,
    ))


@router.get("/tasks/{task_id}/files/{file_id}/download")
async def download_file(
    task_id: str,
    file_id: str,
    variant: str = "original",
    db: AsyncSession = Depends(get_db),
):
    if variant != "original":
        raise AppError(
            ErrorCode.RESOURCE_NOT_FOUND,
            "文件版本不存在",
            404,
            {"variant": variant},
        )
    f = await file_service.get_task_file(db, task_id, file_id)
    abs_path = storage.get_abs_path(f.file_path)
    if not abs_path.exists():
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "文件物理路径不存在", 404, {"file_id": file_id})
    return FileResponse(
        path=str(abs_path),
        filename=f.file_name,
        media_type=f.mime_type or "application/octet-stream",
    )
