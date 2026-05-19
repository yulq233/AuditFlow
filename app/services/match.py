from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.extraction import Extraction
from app.models.document_instance import DocumentInstance
from app.models.match import VoucherDocumentMatch

logger = logging.getLogger("auditflow.match")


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


def _extract_amount(data: dict, doc_type: str) -> float:
    """Extract monetary amount from document data based on type."""
    if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票", "住宿费发票"):
        return data.get("total_with_tax", 0) or 0
    elif doc_type == "银行电子回单":
        return data.get("amount", 0) or 0
    elif doc_type == "铁路电子客票":
        return data.get("total_amount", 0) or data.get("ticket_price", 0) or 0
    elif doc_type == "航空运输电子客票行程单":
        return data.get("total_amount", 0) or 0
    elif doc_type == "银行对账单":
        return 0  # Individual transactions handled separately
    return data.get("amount", 0) or data.get("total_with_tax", 0) or 0


def _extract_date(data: dict, doc_type: str) -> str:
    if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票", "住宿费发票"):
        return data.get("issue_date", "") or ""
    elif doc_type == "银行电子回单":
        return (data.get("transaction_date", "") or "")[:10]
    elif doc_type == "铁路电子客票":
        return data.get("travel_date", "") or ""
    elif doc_type == "航空运输电子客票行程单":
        return data.get("flight_date", "") or ""
    elif doc_type == "银行对账单":
        return data.get("period_start", "") or ""
    return data.get("date", "") or ""


def _text_overlap(a: str, b: str) -> bool:
    return any(w in b for w in a if len(w) >= 2)
