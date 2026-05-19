from __future__ import annotations

import io
import json
import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.output_md import generate_markdown_workpaper
from app.services.storage import ensure_dirs, compute_sha256

logger = logging.getLogger("auditflow.output_xlsx")


async def generate_excel_workpaper(
    db: AsyncSession,
    task_id: str,
) -> tuple[str, str]:
    """Generate Excel workpaper. Returns (relative_path, sha256)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "抽凭工作底稿"

    # Sheet 1: Basic info + summary from Markdown (structured as rows)
    md_content = await generate_markdown_workpaper(db, task_id)

    header_font = Font(bold=True, size=14)
    ws.cell(row=1, column=1, value="抽凭工作底稿").font = header_font

    # Write sections as rows
    sections = md_content.split("\n## ")
    row = 3
    for section in sections:
        if not section.strip():
            continue
        lines = section.strip().split("\n")
        header = lines[0].strip("# ").strip()
        ws.cell(row=row, column=1, value=header).font = Font(bold=True, size=12)
        row += 1
        for line in lines[1:]:
            ws.cell(row=row, column=1, value=line.strip())
            row += 1
        row += 1

    # Save
    _, derived = ensure_dirs(task_id)
    xlsx_path = derived / "workpaper.xlsx"
    wb.save(str(xlsx_path))

    from app.config import settings
    rel_path = str(xlsx_path.relative_to(Path(settings.storage_root)))
    file_hash = compute_sha256(xlsx_path)

    return rel_path, file_hash
