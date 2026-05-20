from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.document_fields import extract_amount as _extract_amount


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
    doc_ids = [
        d.get("document_id")
        or d.get("invoice_no")
        or d.get("receipt_no")
        or d.get("ticket_no")
        or d.get("file_hash")
        or d.get("instance_id")
        or d.get("extraction_id")
        for d in document_extractions
    ]
    doc_ids = [x for x in doc_ids if x]
    seen = set()
    dups = [x for x in doc_ids if x in seen or seen.add(x)]
    if dups:
        results.append(RuleResult(
            "DUPLICATE_001", "重复单据检测", "fail", "high",
            f"检测到重复单据: {dups}",
            ["document_ids"],
        ))

    # R6: 日期合理性校验
    voucher_date = voucher_data.get("date")
    if voucher_date:
        from datetime import datetime, timezone
        for d in document_extractions:
            doc_date = (
                d.get("issue_date")
                or d.get("transaction_date")
                or d.get("flight_date")
                or d.get("travel_date")
                or d.get("sale_date")
            )
            if doc_date and voucher_date:
                try:
                    vd = datetime.fromisoformat(str(voucher_date)[:10])
                    dd = datetime.fromisoformat(str(doc_date)[:10])
                    diff_days = abs((vd - dd).days)
                    if diff_days > 365:
                        results.append(RuleResult(
                            "DATE_001", "日期合理性校验", "warn", "medium",
                            f"凭证日期({voucher_date})与附件日期({doc_date})相差{diff_days}天，超过一年",
                            ["voucher.date", f"document.{d.get('document_type', '')}.date"],
                        ))
                        break
                except (ValueError, TypeError):
                    pass

    # R7: 关键字段完整性校验
    key_fields_by_type = {
        "增值税发票": ["invoice_code", "invoice_number", "total_with_tax"],
        "增值税专用发票": ["invoice_code", "invoice_number", "total_with_tax"],
        "增值税普通发票": ["invoice_code", "invoice_number", "total_with_tax"],
        "银行电子回单": ["amount", "transaction_date"],
        "航空运输电子客票行程单": ["ticket_number", "total_amount"],
        "铁路电子客票": ["ticket_number", "total_amount"],
        "住宿费发票": ["invoice_number", "total_with_tax"],
        "银行对账单": ["account_number", "period_start", "period_end"],
    }
    for d in document_extractions:
        doc_type = d.get("document_type", "")
        key_fields = key_fields_by_type.get(doc_type, [])
        missing = [f for f in key_fields if not d.get(f)]
        if missing:
            results.append(RuleResult(
                "FIELD_001", f"关键字段完整性校验({doc_type})", "warn", "low",
                f"附件类型「{doc_type}」缺少关键字段: {', '.join(missing)}",
                [f"document.{f}" for f in missing],
            ))

    # R8: 金额合理性校验
    for d in document_extractions:
        amount = _extract_amount(d, d.get("document_type", ""))
        if amount == 0:
            results.append(RuleResult(
                "AMOUNT_002", "金额合理性校验", "warn", "medium",
                f"附件类型「{d.get('document_type', '')}」金额为0，可能为未识别或空票据",
                [f"document.{d.get('document_type', '')}.amount"],
            ))
            break
        # 发票金额是否过大（单张超过100万）
        doc_type = d.get("document_type", "")
        if doc_type in ("增值税发票", "增值税专用发票", "增值税普通发票") and amount > 1_000_000:
            results.append(RuleResult(
                "AMOUNT_003", "发票金额异常", "warn", "low",
                f"发票金额({amount:.2f})超过100万元，建议关注",
                [f"document.{doc_type}.amount"],
            ))

    # R9: 交易对手一致性校验
    voucher_counterparty = voucher_data.get("counterparty") or voucher_data.get("supplier_name")
    if voucher_counterparty:
        for d in document_extractions:
            doc_counterparty = (
                d.get("seller", {}).get("name") if isinstance(d.get("seller"), dict) else None
            ) or d.get("opposite_name") or d.get("airline")
            if doc_counterparty and voucher_counterparty not in doc_counterparty and doc_counterparty not in voucher_counterparty:
                results.append(RuleResult(
                    "PARTY_001", "交易对手一致性校验", "warn", "medium",
                    f"凭证对方单位({voucher_counterparty})与附件对方({doc_counterparty})不一致",
                    ["voucher.counterparty", f"document.{d.get('document_type', '')}.counterparty"],
                ))
                break

    return results


async def run_voucher_instance_rules(
    db: AsyncSession,
    task_id: str,
) -> list[RuleResult]:
    """Run database-backed rules against persisted VoucherInstance records."""
    from app.models.voucher import VoucherInstance
    from sqlalchemy import select

    results: list[RuleResult] = []
    vi_result = await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id)
    )
    for inst in vi_result.scalars().all():
        total_debit = inst.total_debit or 0
        total_credit = inst.total_credit or 0

        # V1: 借贷平衡
        if abs(total_debit - total_credit) > 0.01:
            results.append(RuleResult(
                "VBALANCE_001", "凭证借贷平衡(实例级)", "fail", "high",
                f"凭证 {inst.voucher_no or inst.id} 借方({total_debit}) ≠ 贷方({total_credit})，差异{abs(total_debit - total_credit):.2f}",
                [f"voucher_instance.{inst.id}.total_debit", f"voucher_instance.{inst.id}.total_credit"],
            ))

        # V2: 凭证头字段缺失
        missing = []
        if not inst.voucher_no:
            missing.append("凭证号")
        if not inst.voucher_date:
            missing.append("凭证日期")
        if missing:
            results.append(RuleResult(
                "VHEADER_001", "凭证头字段完整性", "warn", "medium",
                f"凭证实例 {inst.id} 缺少: {', '.join(missing)}",
                [f"voucher_instance.{inst.id}.{f}" for f in ("voucher_no", "voucher_date") if f not in missing],
            ))

    return results
