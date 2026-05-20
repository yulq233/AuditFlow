from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from app.config import settings
from app.errors import AppError, ErrorCode


def _task_dir(task_id: str) -> Path:
    return Path(settings.storage_root) / task_id


def ensure_dirs(task_id: str) -> tuple[Path, Path]:
    original = _task_dir(task_id) / "original"
    derived = _task_dir(task_id) / "derived"
    original.mkdir(parents=True, exist_ok=True)
    derived.mkdir(parents=True, exist_ok=True)
    return original, derived


def safe_file_name(file_name: str) -> str:
    name = Path(file_name).name.strip()
    if not name or name in {".", ".."}:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "文件名无效",
            400,
            {"file_name": file_name},
        )
    return name


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def save_upload(task_id: str, content: bytes, file_name: str) -> tuple[str, str]:
    """
    保存上传文件到 storage/{task_id}/original/
    返回 (相对路径, sha256)
    """
    original_dir, _ = ensure_dirs(task_id)
    safe_name = safe_file_name(file_name)
    dest = original_dir / safe_name
    stem, ext = os.path.splitext(safe_name)
    counter = 1
    while dest.exists():
        dest = original_dir / f"{stem}_{counter}{ext}"
        counter += 1
    dest = dest.resolve()
    storage_root = Path(settings.storage_root).resolve()
    if not dest.is_relative_to(storage_root):
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "文件路径无效",
            400,
            {"file_name": file_name},
        )
    dest.write_bytes(content)
    file_hash = compute_sha256(dest)
    rel_path = str(dest.relative_to(storage_root))
    return rel_path, file_hash


def get_abs_path(relative_path: str) -> Path:
    storage_root = Path(settings.storage_root).resolve()
    abs_path = (storage_root / relative_path).resolve()
    if not abs_path.is_relative_to(storage_root):
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "文件路径无效",
            400,
            {"path": relative_path},
        )
    return abs_path


def delete_relative_file(relative_path: str) -> None:
    path = get_abs_path(relative_path)
    if path.exists() and path.is_file():
        path.unlink()


def delete_task_files(task_id: str) -> None:
    task_dir = _task_dir(task_id)
    if task_dir.exists():
        shutil.rmtree(task_dir)
