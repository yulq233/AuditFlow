from __future__ import annotations

from pathlib import Path

import fitz
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.output_md import generate_markdown_workpaper
from app.services.storage import compute_sha256, ensure_dirs


async def generate_pdf_workpaper(db: AsyncSession, task_id: str) -> tuple[str, str]:
    md_content = await generate_markdown_workpaper(db, task_id)
    _, derived = ensure_dirs(task_id)
    pdf_path = derived / "workpaper.pdf"

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 50
    line_height = 14

    for line in md_content.splitlines():
        text = line.strip()
        if not text:
            y += line_height
            continue
        if y > 800:
            page = doc.new_page(width=595, height=842)
            y = 50
        page.insert_text((50, y), text, fontsize=10, fontname="helv")
        y += line_height

    doc.save(str(pdf_path))
    doc.close()
    rel_path = str(pdf_path.relative_to(Path(settings.storage_root)))
    return rel_path, compute_sha256(pdf_path)
