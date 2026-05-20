from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models.document_instance import DocumentInstance
from app.models.extraction import Extraction
from app.models.match import VoucherDocumentMatch
from app.models.run import Run
from app.models.task import Task

_run_queue: asyncio.Queue[str] = asyncio.Queue()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_run(
    db: AsyncSession,
    task_id: str,
    run_mode: str,
    options: dict | None,
) -> Run:
    active = await db.execute(
        select(Run).where(
            Run.task_id == task_id,
            Run.status.in_(("queued", "preprocessing", "running")),
        )
    )
    if active.scalar_one_or_none() is not None:
        raise AppError(
            ErrorCode.RUN_ALREADY_STARTED,
            "任务已有运行中的执行",
            409,
            {"task_id": task_id},
        )

    run = Run(
        task_id=task_id,
        run_mode=run_mode,
        options_json=json.dumps(options, ensure_ascii=False) if options else None,
        status="queued",
        current_step="等待处理",
    )
    db.add(run)
    await db.flush()
    await db.commit()
    await _run_queue.put(run.id)
    return run


async def get_run(db: AsyncSession, run_id: str) -> Run:
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if run is None:
        raise AppError(ErrorCode.RUN_NOT_FOUND, f"运行 {run_id} 不存在", 404, {"run_id": run_id})
    return run


async def get_task_run(db: AsyncSession, task_id: str, run_id: str) -> Run:
    result = await db.execute(select(Run).where(Run.id == run_id, Run.task_id == task_id))
    run = result.scalar_one_or_none()
    if run is None:
        raise AppError(
            ErrorCode.RUN_NOT_FOUND,
            f"运行 {run_id} 不存在",
            404,
            {"task_id": task_id, "run_id": run_id},
        )
    return run


async def list_task_runs(db: AsyncSession, task_id: str) -> list[Run]:
    result = await db.execute(
        select(Run).where(Run.task_id == task_id).order_by(Run.created_at.desc())
    )
    return list(result.scalars().all())


async def cancel_run(db: AsyncSession, task_id: str, run_id: str) -> Run:
    run = await get_task_run(db, task_id, run_id)
    if run.status in ("completed", "failed", "cancelled"):
        raise AppError(
            ErrorCode.TASK_STATUS_INVALID,
            f"运行 {run_id} 当前状态 {run.status}，无法取消",
            409,
            {"run_id": run_id, "current_status": run.status},
        )
    run.cancel_requested = 1
    run.status = "cancelled"
    run.finished_at = _utcnow()
    await db.execute(update(Task).where(Task.id == task_id).values(status="cancelled"))
    await db.flush()
    return run


async def _set_run_status(
    db: AsyncSession,
    run: Run,
    status: str,
    *,
    progress: int | None = None,
    current_step: str | None = None,
    error: str | None = None,
) -> None:
    run.status = status
    if progress is not None:
        run.progress = progress
    if current_step is not None:
        run.current_step = current_step
    if error is not None:
        run.error = error
    if status == "preprocessing" and run.started_at is None:
        run.started_at = _utcnow()
    if status in ("completed", "failed", "cancelled"):
        run.finished_at = _utcnow()
    await db.flush()


async def _is_cancelled(db: AsyncSession, run: Run) -> bool:
    await db.refresh(run)
    return run.cancel_requested == 1 or run.status == "cancelled"


async def run_worker() -> None:
    """
    Background worker consuming persisted run IDs.
    """
    from app.database import async_session
    from app.services.file import get_task_files
    from app.services.pipeline import process_attachment, process_voucher

    while True:
        run_id = await _run_queue.get()
        try:
            async with async_session() as db:
                run = await get_run(db, run_id)
                if await _is_cancelled(db, run):
                    continue

                await _set_run_status(db, run, "preprocessing", progress=0, current_step="文件预处理")
                await db.execute(update(Task).where(Task.id == run.task_id).values(status="running"))
                await db.commit()

                doc_exts: list[Extraction] = []
                rule_results = []
                voucher_data: dict = {}

                files = await get_task_files(db, run.task_id)
                vouchers = [f for f in files if f.role == "voucher"]
                attachments = [f for f in files if f.role == "attachment"]

                async def _update_step(step: str, progress_pct: int | None = None):
                    await _set_run_status(db, run, "running", current_step=step, progress=progress_pct)
                    await db.commit()

                await _set_run_status(db, run, "running", progress=10, current_step="凭证识别")
                await db.commit()
                for v in vouchers:
                    if await _is_cancelled(db, run):
                        break
                    await process_voucher(db, run.task_id, v, on_progress=_update_step)

                await _set_run_status(db, run, "running", progress=30, current_step="附件识别")
                await db.commit()
                total = len(attachments)
                for i, att in enumerate(attachments):
                    if await _is_cancelled(db, run):
                        break
                    await _set_run_status(
                        db,
                        run,
                        "running",
                        progress=30 + int(60 * i / max(total, 1)),
                        current_step=f"附件分类和识别 ({i + 1}/{total})",
                    )
                    await db.commit()
                    await process_attachment(db, run.task_id, att, on_progress=_update_step)

                if not await _is_cancelled(db, run):
                    await _set_run_status(db, run, "running", progress=70, current_step="凭证与单据匹配")
                    from app.services.match import match_voucher_lines_to_documents

                    doc_exts = list(
                        (
                            await db.execute(
                                select(Extraction).where(
                                    Extraction.task_id == run.task_id,
                                    Extraction.document_type != "记账凭证",
                                )
                            )
                        ).scalars().all()
                    )
                    doc_insts = {
                        inst.id: inst
                        for inst in (
                            await db.execute(
                                select(DocumentInstance).where(DocumentInstance.task_id == run.task_id)
                            )
                        ).scalars().all()
                    }
                    pairs = [
                        (doc_insts[e.instance_id], e)
                        for e in doc_exts
                        if e.instance_id in doc_insts
                    ]
                    await match_voucher_lines_to_documents(db, run.task_id, pairs)

                if not await _is_cancelled(db, run):
                    await _set_run_status(db, run, "running", progress=80, current_step="规则校验")

                    # Read selected_rules from task metadata (backward compatible)
                    task_result = await db.execute(select(Task).where(Task.id == run.task_id))
                    task = task_result.scalar_one()
                    metadata = json.loads(task.metadata_json or "{}")
                    selected_rules = metadata.get("selected_rules")

                    from app.services.rules import run_all_rules
                    from app.services.rules import run_voucher_instance_rules
                    from app.models.voucher import VoucherInstance

                    voucher_instances = list(
                        (
                            await db.execute(
                                select(VoucherInstance).where(VoucherInstance.task_id == run.task_id)
                            )
                        ).scalars().all()
                    )
                    voucher_data = {
                        "total_debit": sum((v.total_debit or 0) for v in voucher_instances),
                        "total_credit": sum((v.total_credit or 0) for v in voucher_instances),
                        "date": voucher_instances[0].voucher_date if voucher_instances else None,
                        "voucher_instance_count": len(voucher_instances),
                    }
                    doc_ext_data = []
                    for e in doc_exts:
                        data = json.loads(e.extracted_json or "{}")
                        if isinstance(data, dict):
                            data.setdefault("extraction_id", e.id)
                            data.setdefault("instance_id", e.instance_id)
                            data.setdefault("document_type", e.document_type)
                        doc_ext_data.append(data)
                    match_data = [
                        {
                            "voucher_entry_index": m.voucher_entry_index,
                            "match_type": m.match_type,
                            "allocation_amount": m.allocation_amount,
                        }
                        for m in (
                            await db.execute(
                                select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == run.task_id)
                            )
                        ).scalars().all()
                    ]
                    rule_results = await run_all_rules(db, run.task_id, voucher_data, doc_ext_data, match_data, selected_rules=selected_rules)
                    rule_results.extend(await run_voucher_instance_rules(db, run.task_id, selected_rules=selected_rules))

                if not await _is_cancelled(db, run):
                    await _set_run_status(db, run, "running", progress=90, current_step="AI风险分析")
                    from app.services.risk import analyze_risk

                    rule_dicts = [
                        {
                            "rule_id": r.rule_id,
                            "rule_name": r.rule_name,
                            "status": r.status,
                            "severity": r.severity,
                            "finding": r.finding,
                        }
                        for r in rule_results
                    ]
                    await analyze_risk(db, run.task_id, voucher_data or {}, doc_ext_data, rule_dicts)

                if not await _is_cancelled(db, run):
                    from app.services.review import generate_review_queue

                    review_items = await generate_review_queue(db, run.task_id)
                    if review_items:
                        await db.execute(update(Task).where(Task.id == run.task_id).values(status="needs_review"))

                if not await _is_cancelled(db, run):
                    await _set_run_status(db, run, "running", progress=95, current_step="底稿生成")
                    from app.services.output_md import generate_markdown_workpaper
                    from app.services.output_xlsx import generate_excel_workpaper
                    from app.services.output_docx import generate_word_workpaper
                    from app.services.output_pdf import generate_pdf_workpaper
                    from app.services.webhook import send_webhook

                    await generate_markdown_workpaper(db, run.task_id)
                    await generate_excel_workpaper(db, run.task_id)
                    await generate_word_workpaper(db, run.task_id)
                    await generate_pdf_workpaper(db, run.task_id)
                    if run.cancel_requested != 1:
                        final_status = "needs_review" if review_items else "completed"
                        await send_webhook(db, run.task_id, "analysis_completed", final_status, run.id)
                        await db.execute(update(Task).where(Task.id == run.task_id).values(status=final_status))
                        await _set_run_status(db, run, "completed", progress=100, current_step="完成")

                await db.commit()

        except Exception as e:
            logger = logging.getLogger("auditflow.run")
            logger.exception("Run %s failed", run_id)
            async with async_session() as db:
                try:
                    run = await get_run(db, run_id)
                    await _set_run_status(db, run, "failed", error=str(e))
                    await db.execute(update(Task).where(Task.id == run.task_id).values(status="failed"))
                    await db.commit()
                except Exception:
                    logger.exception("Failed to persist run failure for %s", run_id)
        finally:
            _run_queue.task_done()
