from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError, ErrorCode
from app.models.file import File
from app.services.storage import save_upload, safe_file_name


async def save_voucher_file(
    db: AsyncSession, task_id: str, file_name: str, content: bytes,
    mime_type: str | None, uploader: str | None,
) -> File:
    stored_name = safe_file_name(file_name)
    rel_path, file_hash = save_upload(task_id, content, stored_name)

    f = File(
        task_id=task_id,
        role="voucher",
        file_name=stored_name,
        file_path=rel_path,
        file_hash=file_hash,
        mime_type=mime_type,
        source_type="local_upload",
        uploader=uploader,
    )
    db.add(f)
    await db.flush()
    return f


async def save_attachment_file(
    db: AsyncSession, task_id: str, file_name: str, content: bytes,
    mime_type: str | None, uploader: str | None,
) -> File:
    stored_name = safe_file_name(file_name)
    if len(content) > settings.max_attachment_size_bytes:
        raise AppError(
            ErrorCode.ATTACHMENT_FILE_TOO_LARGE,
            f"单个附件文件不能超过 {settings.max_attachment_size_mb}MB",
            400,
            {"file_name": stored_name, "max_size_mb": settings.max_attachment_size_mb},
        )

    rel_path, file_hash = save_upload(task_id, content, stored_name)

    f = File(
        task_id=task_id,
        role="attachment",
        file_name=stored_name,
        file_path=rel_path,
        file_hash=file_hash,
        mime_type=mime_type,
        source_type="local_upload",
        uploader=uploader,
    )
    db.add(f)
    await db.flush()
    return f


async def get_task_files(db: AsyncSession, task_id: str) -> list[File]:
    stmt = select(File).where(File.task_id == task_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_file(db: AsyncSession, file_id: str) -> File:
    stmt = select(File).where(File.id == file_id)
    result = await db.execute(stmt)
    f = result.scalar_one_or_none()
    if f is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, f"文件 {file_id} 不存在", 404, {"file_id": file_id})
    return f


async def get_task_file(db: AsyncSession, task_id: str, file_id: str) -> File:
    stmt = select(File).where(File.id == file_id, File.task_id == task_id)
    result = await db.execute(stmt)
    f = result.scalar_one_or_none()
    if f is None:
        raise AppError(
            ErrorCode.RESOURCE_NOT_FOUND,
            f"文件 {file_id} 不存在",
            404,
            {"task_id": task_id, "file_id": file_id},
        )
    return f


async def check_duplicate_hash(db: AsyncSession, task_id: str, file_hash: str) -> File | None:
    stmt = select(File).where(File.task_id == task_id, File.file_hash == file_hash)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
