from __future__ import annotations

from pathlib import Path

from docx import Document
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.output_md import generate_markdown_workpaper
from app.services.storage import compute_sha256, ensure_dirs


async def generate_word_workpaper(db: AsyncSession, task_id: str) -> tuple[str, str]:
    md_content = await generate_markdown_workpaper(db, task_id)
    document = Document()

    for line in md_content.splitlines():
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        elif line.strip():
            document.add_paragraph(line.strip())

    _, derived = ensure_dirs(task_id)
    docx_path = derived / "workpaper.docx"
    document.save(str(docx_path))
    rel_path = str(docx_path.relative_to(Path(settings.storage_root)))
    return rel_path, compute_sha256(docx_path)
