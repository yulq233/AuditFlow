from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.extraction import Extraction
from app.models.document_instance import DocumentInstance
from app.models.match import VoucherDocumentMatch
from app.services.document_fields import extract_amount as _extract_amount
from app.services.document_fields import extract_date as _extract_date

logger = logging.getLogger("auditflow.match")


async def match_voucher_lines_to_documents(
    db: AsyncSession,
    task_id: str,
    document_instances: list[tuple[DocumentInstance, Extraction]],
) -> list[VoucherDocumentMatch]:
    from app.models.voucher import VoucherInstance, VoucherLine

    inst_result = await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id)
    )
    instances = {inst.id: inst for inst in inst_result.scalars().all()}

    line_result = await db.execute(
        select(VoucherLine)
        .where(VoucherLine.task_id == task_id)
        .order_by(VoucherLine.voucher_instance_id, VoucherLine.line_no)
    )
    lines = list(line_result.scalars().all())

    matches: list[VoucherDocumentMatch] = []
    for line in lines:
        voucher_instance = instances.get(line.voucher_instance_id)
        entry_amount = (line.debit_amount or 0) if (line.debit_amount or 0) > 0 else (line.credit_amount or 0)
        best_match = None
        best_score = 0.0
        match_basis: list[str] = []

        for doc_inst, doc_ext in document_instances:
            doc_data = json.loads(doc_ext.extracted_json or "{}")
            doc_amount = _extract_amount(doc_data, doc_ext.document_type)
            doc_date = _extract_date(doc_data, doc_ext.document_type)

            score = 0.0
            basis: list[str] = []

            if entry_amount > 0 and doc_amount > 0:
                diff = abs(entry_amount - doc_amount)
                if diff < 0.01:
                    score += 0.5
                    basis.append("金额完全一致")
                elif diff / entry_amount < 0.05:
                    score += 0.3
                    basis.append(f"金额接近(差异{diff:.2f})")

            voucher_date = voucher_instance.voucher_date if voucher_instance else None
            if voucher_date and doc_date:
                score += 0.2
                basis.append(f"日期可比较(凭证:{voucher_date}, 单据:{doc_date})")

            if _text_overlap(line.summary or "", doc_ext.document_type):
                score += 0.15
                basis.append(f"摘要与单据类型匹配({doc_ext.document_type})")

            if score > best_score:
                best_score = score
                best_match = (doc_inst, doc_ext)
                match_basis = basis

        if best_match and best_score >= 0.3:
            doc_inst, _ = best_match
            match = VoucherDocumentMatch(
                task_id=task_id,
                voucher_instance_id=line.voucher_instance_id,
                voucher_line_id=line.id,
                voucher_entry_index=line.line_no - 1,
                document_instance_id=doc_inst.id,
                match_type="full",
                allocation_amount=entry_amount,
                match_score=round(best_score, 4),
                match_basis_json=json.dumps(match_basis, ensure_ascii=False),
                status="auto",
            )
        else:
            match = VoucherDocumentMatch(
                task_id=task_id,
                voucher_instance_id=line.voucher_instance_id,
                voucher_line_id=line.id,
                voucher_entry_index=line.line_no - 1,
                document_instance_id=None,
                match_type="unmatched",
                allocation_amount=entry_amount,
                match_score=0.0,
                match_basis_json=json.dumps(["未找到匹配单据实例"], ensure_ascii=False),
                status="auto",
            )
        db.add(match)
        matches.append(match)

    await db.flush()
    logger.info("Matched %s voucher lines for task %s", len(matches), task_id)
    return matches


async def match_voucher_to_documents(
    db: AsyncSession,
    task_id: str,
    voucher_extraction: Extraction,
    document_instances: list[tuple[DocumentInstance, Extraction]],
) -> list[VoucherDocumentMatch]:
    """
    Match voucher entries to document instances by amount + date proximity.
    Creates VoucherDocumentMatch records.
    """
    voucher_data = json.loads(voucher_extraction.extracted_json or "{}")
    entries = voucher_data.get("entries", [])
    matches: list[VoucherDocumentMatch] = []

    for entry_idx, entry in enumerate(entries):
        debit = entry.get("debit_amount", 0) or 0
        credit = entry.get("credit_amount", 0) or 0
        entry_amount = debit if debit > 0 else credit
        entry_summary = entry.get("summary", "")
        entry_account = entry.get("account_name", "")

        best_match = None
        best_score = 0.0
        match_basis: list[str] = []

        for doc_inst, doc_ext in document_instances:
            doc_data = json.loads(doc_ext.extracted_json or "{}")
            doc_amount = _extract_amount(doc_data, doc_ext.document_type)
            doc_date = _extract_date(doc_data, doc_ext.document_type)

            score = 0.0
            basis: list[str] = []

            # Amount match
            if entry_amount > 0 and doc_amount > 0:
                diff = abs(entry_amount - doc_amount)
                if diff < 0.01:
                    score += 0.5
                    basis.append("金额完全一致")
                elif diff / entry_amount < 0.05:
                    score += 0.3
                    basis.append(f"金额接近(差异{diff:.2f})")

            # Date proximity (voucher date vs document date)
            voucher_date = voucher_data.get("date", "")
            if voucher_date and doc_date:
                score += 0.2
                basis.append(f"日期可比较(凭证:{voucher_date}, 单据:{doc_date})")

            # Summary/account matching
            if _text_overlap(entry_summary, doc_ext.document_type):
                score += 0.15
                basis.append(f"摘要与单据类型匹配({doc_ext.document_type})")

            if score > best_score:
                best_score = score
                match_basis = basis
                best_match = (doc_inst, doc_ext)

        if best_match and best_score >= 0.3:
            doc_inst, doc_ext = best_match
            match = VoucherDocumentMatch(
                task_id=task_id,
                voucher_extraction_id=voucher_extraction.id,
                voucher_entry_index=entry_idx,
                document_instance_id=doc_inst.id,
                match_type="full",
                allocation_amount=entry_amount,
                match_score=round(best_score, 4),
                match_basis_json=json.dumps(match_basis, ensure_ascii=False),
                status="auto",
            )
            db.add(match)
            matches.append(match)
        else:
            # Unmatched entry
            match = VoucherDocumentMatch(
                task_id=task_id,
                voucher_extraction_id=voucher_extraction.id,
                voucher_entry_index=entry_idx,
                document_instance_id="",
                match_type="unmatched",
                allocation_amount=entry_amount,
                match_score=0.0,
                match_basis_json=json.dumps(["未找到匹配单据实例"]),
                status="auto",
            )
            db.add(match)
            matches.append(match)

    await db.flush()
    logger.info(f"Matched {len(matches)} entries for voucher {voucher_extraction.id}")
    return matches


def _text_overlap(a: str, b: str) -> bool:
    return any(w in b for w in a.split() if len(w) >= 2)
