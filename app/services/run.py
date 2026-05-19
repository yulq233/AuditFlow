from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select

from app.errors import AppError, ErrorCode
from app.models.extraction import Extraction
from app.models.document_instance import DocumentInstance
from app.models.match import VoucherDocumentMatch


@dataclass
class RunState:
    run_id: str
    task_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    _cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


_runs: dict[str, RunState] = {}
_run_queue: asyncio.Queue[RunState] = asyncio.Queue()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_run(task_id: str, run_mode: str, options: dict | None) -> RunState:
    run_id = uuid.uuid4().hex[:16]
    state = RunState(
        run_id=run_id,
        task_id=task_id,
        status="queued",
        current_step="等待处理",
    )
    _runs[run_id] = state
    await _run_queue.put(state)
    return state


async def get_run(run_id: str) -> RunState:
    state = _runs.get(run_id)
    if state is None:
        raise AppError(ErrorCode.RUN_NOT_FOUND, f"运行 {run_id} 不存在", 404, {"run_id": run_id})
    return state


async def cancel_run(run_id: str) -> RunState:
    state = await get_run(run_id)
    if state.status in ("completed", "failed", "cancelled"):
        raise AppError(
            ErrorCode.TASK_STATUS_INVALID,
            f"运行 {run_id} 当前状态 {state.status}，无法取消",
            409, {"run_id": run_id, "current_status": state.status},
        )
    state._cancel_event.set()
    state.status = "cancelled"
    state.finished_at = _utcnow()
    return state


async def update_run_status(run_id: str, status: str, progress: int = 0, current_step: str | None = None):
    state = await get_run(run_id)
    state.status = status
    state.progress = progress
    if current_step:
        state.current_step = current_step
    if status in ("completed", "failed"):
        state.finished_at = _utcnow()
    if status == "preprocessing" and state.started_at is None:
        state.started_at = _utcnow()


async def is_cancelled(run_id: str) -> bool:
    state = _runs.get(run_id)
    return state._cancel_event.is_set() if state else False


async def run_worker() -> None:
    """
    Background worker consuming the run queue.
    Each run processes: voucher -> attachment classification -> split -> extract -> validate -> evidence.
    """
    from app.database import async_session
    from app.services.pipeline import process_voucher, process_attachment
    from app.services.file import get_task_files

    while True:
        run_state = await _run_queue.get()
        try:
            run_state.status = "preprocessing"
            run_state.started_at = _utcnow()
            run_state.current_step = "文件预处理"

            async with async_session() as db:
                # Get task files
                files = await get_task_files(db, run_state.task_id)
                vouchers = [f for f in files if f.role == "voucher"]
                attachments = [f for f in files if f.role == "attachment"]

                # Process voucher
                run_state.current_step = "凭证识别"
                run_state.progress = 10
                for v in vouchers:
                    if run_state._cancel_event.is_set():
                        break
                    await process_voucher(db, run_state.task_id, v)

                # Process attachments
                run_state.current_step = "附件识别"
                run_state.progress = 30
                total = len(attachments)
                for i, att in enumerate(attachments):
                    if run_state._cancel_event.is_set():
                        break
                    run_state.current_step = f"附件分类和识别 ({i+1}/{total})"
                    await process_attachment(db, run_state.task_id, att)
                    run_state.progress = 30 + int(60 * (i + 1) / max(total, 1))

                # 5. Matching
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "凭证与单据匹配"
                    run_state.progress = 70
                    import json
                    from app.services.match import match_voucher_to_documents

                    voucher_ext = (await db.execute(
                        select(Extraction).where(
                            Extraction.task_id == run_state.task_id,
                            Extraction.document_type == "记账凭证",
                        )
                    )).scalar_one_or_none()

                    doc_exts = []
                    if voucher_ext:
                        doc_insts = (await db.execute(
                            select(DocumentInstance).where(DocumentInstance.task_id == run_state.task_id)
                        )).scalars().all()
                        doc_exts = (await db.execute(
                            select(Extraction).where(
                                Extraction.task_id == run_state.task_id,
                                Extraction.document_type != "记账凭证",
                            )
                        )).scalars().all()
                        pairs = list(zip(doc_insts, doc_exts))
                        await match_voucher_to_documents(db, run_state.task_id, voucher_ext, pairs)

                # 6. Rule validation
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "规则校验"
                    run_state.progress = 80
                    import json
                    from app.services.rules import run_all_rules

                    voucher_data = json.loads(voucher_ext.extracted_json or "{}") if voucher_ext else {}
                    doc_ext_data = [
                        json.loads(e.extracted_json or "{}")
                        for e in doc_exts
                    ]
                    match_data = [
                        {
                            "voucher_entry_index": m.voucher_entry_index,
                            "match_type": m.match_type,
                            "allocation_amount": m.allocation_amount,
                        }
                        for m in (await db.execute(
                            select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == run_state.task_id)
                        )).scalars().all()
                    ]
                    rule_results = await run_all_rules(db, run_state.task_id, voucher_data, doc_ext_data, match_data)

                # 7. AI risk analysis
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "AI风险分析"
                    run_state.progress = 90
                    import json
                    from app.services.risk import analyze_risk

                    rule_dicts = [
                        {"rule_id": r.rule_id, "rule_name": r.rule_name, "status": r.status, "severity": r.severity, "finding": r.finding}
                        for r in rule_results
                    ]
                    analysis = await analyze_risk(db, run_state.task_id, voucher_data or {}, doc_ext_data, rule_dicts)

                # 8. Review queue
                if not run_state._cancel_event.is_set():
                    from app.services.review import generate_review_queue

                    review_items = await generate_review_queue(db, run_state.task_id)
                    if review_items:
                        from app.models.task import Task
                        from sqlalchemy import update
                        await db.execute(
                            update(Task).where(Task.id == run_state.task_id).values(status="needs_review")
                        )

                # 9. Workpaper generation
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "底稿生成"
                    run_state.progress = 95
                    from app.services.output_md import generate_markdown_workpaper
                    from app.services.output_xlsx import generate_excel_workpaper
                    from app.services.webhook import send_webhook

                    md_content = await generate_markdown_workpaper(db, run_state.task_id)
                    xlsx_path, xlsx_hash = await generate_excel_workpaper(db, run_state.task_id)
                    await send_webhook(db, run_state.task_id, "analysis_completed", "completed", run_state.run_id)
                    await db.commit()

                if not run_state._cancel_event.is_set():
                    run_state.status = "completed"
                    run_state.progress = 100
                    run_state.current_step = "完成"
                    run_state.finished_at = _utcnow()

        except Exception as e:
            logger = logging.getLogger("auditflow.run")
            logger.exception(f"Run {run_state.run_id} failed")
            run_state.status = "failed"
            run_state.error = str(e)
            run_state.finished_at = _utcnow()
        finally:
            _run_queue.task_done()
