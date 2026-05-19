from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.output_md import generate_markdown_workpaper
from app.services.output_xlsx import generate_excel_workpaper
from app.services.storage import get_abs_path

router = APIRouter(tags=["workpapers"])


@router.get("/tasks/{task_id}/workpapers/markdown")
async def download_markdown(task_id: str, db: AsyncSession = Depends(get_db)):
    md = await generate_markdown_workpaper(db, task_id)
    return PlainTextResponse(md, media_type="text/markdown")


@router.get("/tasks/{task_id}/workpapers/excel")
async def download_excel(task_id: str, db: AsyncSession = Depends(get_db)):
    rel_path, _ = await generate_excel_workpaper(db, task_id)
    abs_path = get_abs_path(rel_path)
    return FileResponse(
        path=str(abs_path),
        filename="workpaper.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
