from __future__ import annotations

from pydantic import BaseModel


class FileInfo(BaseModel):
    file_id: str
    file_name: str
    file_hash: str
    file_size: int
    mime_type: str | None = None


class FileUploadResponse(BaseModel):
    task_id: str
    status: str
    voucher_file: FileInfo | None = None
    attachment_files: list[FileInfo] = []


class FileDownloadInfo(BaseModel):
    file_id: str
    file_name: str
    file_path: str
    mime_type: str | None
    download_url: str
