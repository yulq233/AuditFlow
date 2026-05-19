from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class RuleResult:
    rule_id: str
    rule_name: str
    status: str  # pass / fail / warn
    severity: str  # low / medium / high
    finding: str
    evidence: list[str]


async def run_all_rules(
    db: AsyncSession,
    task_id: str,
    voucher_data: dict,
    document_extractions: list[dict],
    matches: list[dict],
) -> list[RuleResult]:
    """Run all deterministic rules. Returns list of RuleResult."""
    results: list[RuleResult] = []

    # R1: 借贷平衡
    total_debit = voucher_data.get("total_debit", 0) or 0
    total_credit = voucher_data.get("total_credit", 0) or 0
    if abs(total_debit - total_credit) > 0.01:
        results.append(RuleResult(
            "BALANCE_001", "借贷平衡校验", "fail", "high",
            f"借方({total_debit}) ≠ 贷方({total_credit})，差异{abs(total_debit - total_credit):.2f}",
            ["voucher.total_debit", "voucher.total_credit"],
        ))
    else:
        results.append(RuleResult(
            "BALANCE_001", "借贷平衡校验", "pass", "low",
            "借贷平衡", ["voucher.total_debit", "voucher.total_credit"],
        ))

    # R2: 附件张数校验
    att_count = voucher_data.get("attachments_count", 0) or 0
    actual = len(document_extractions)
    if att_count != actual:
        results.append(RuleResult(
            "ATTACH_COUNT_001", "附件张数校验", "warn", "medium",
            f"凭证记录附件{att_count}张，实际识别{actual}张",
            ["voucher.attachments_count", f"document_extractions({actual})"],
        ))

    # R3: 凭证金额是否被附件支持
    doc_total = sum(
        _extract_amount(d, d.get("document_type", ""))
        for d in document_extractions
    )
    if abs(total_debit - doc_total) > 0.01:
        results.append(RuleResult(
            "AMOUNT_MATCH_001", "凭证金额与附件金额一致性", "warn", "medium",
            f"凭证金额({total_debit})与附件合计({doc_total:.2f})不一致，差异{abs(total_debit - doc_total):.2f}",
            ["voucher.total_debit", "attachments_total"],
        ))

    # R4: 未匹配凭证行
    unmatched_entries = [m for m in matches if m.get("match_type") == "unmatched"]
    if unmatched_entries:
        results.append(RuleResult(
            "MATCH_001", "凭证行匹配完整性", "warn", "low",
            f"{len(unmatched_entries)}条凭证行未匹配到单据实例",
            [f"unmatched_entry_{m['voucher_entry_index']}" for m in unmatched_entries],
        ))

    # R5: 重复检测
    doc_ids = [d.get("id", "") for d in document_extractions]
    seen = set()
    dups = [x for x in doc_ids if x in seen or seen.add(x)]
    if dups:
        results.append(RuleResult(
            "DUPLICATE_001", "重复单据检测", "fail", "high",
            f"检测到重复单据: {dups}",
            ["document_ids"],
        ))

    return results


def _extract_amount(data: dict, doc_type: str) -> float:
    if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票", "住宿费发票"):
        return data.get("total_with_tax", 0) or 0
    elif doc_type == "银行电子回单":
        return data.get("amount", 0) or 0
    elif doc_type in ("铁路电子客票", "航空运输电子客票行程单"):
        return data.get("total_amount", 0) or 0
    return data.get("amount", 0) or data.get("total_with_tax", 0) or 0
