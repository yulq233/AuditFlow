from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.rules.base import Rule, RuleResult, VoucherInstanceRule
from app.services.document_fields import extract_amount as _extract_amount


class BalanceCheck(Rule):
    rule_id = "balance_check"
    display_name = "Balance Check"
    description = "借贷平衡校验"
    severity = "high"
    params = {"tolerance": 0.01}

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        total_debit = voucher_data.get("total_debit", 0) or 0
        total_credit = voucher_data.get("total_credit", 0) or 0
        diff = abs(total_debit - total_credit)
        tolerance = self.params.get("tolerance", 0.01)

        if diff > tolerance:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="fail",
                severity=self.severity,
                finding=f"借方({total_debit}) ≠ 贷方({total_credit})，差异{diff:.2f}",
                evidence=["voucher.total_debit", "voucher.total_credit"],
            )
        return RuleResult(
            rule_id=self.rule_id,
            rule_name=self.display_name,
            status="pass",
            severity=self.severity,
            finding="借贷平衡",
            evidence=["voucher.total_debit", "voucher.total_credit"],
        )


class DuplicateDetection(Rule):
    rule_id = "duplicate_detection"
    display_name = "Duplicate Detection"
    description = "重复单据检测"
    severity = "high"

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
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
        seen: set[str] = set()
        dups = [x for x in doc_ids if x in seen or seen.add(x)]
        if dups:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="fail",
                severity=self.severity,
                finding=f"检测到重复单据: {dups}",
                evidence=["document_ids"],
            )
        return None


class AmountConsistency(Rule):
    rule_id = "amount_consistency"
    display_name = "Amount Consistency"
    description = "凭证金额与附件金额一致性"
    severity = "medium"
    params = {"tolerance": 0.01}

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        total_debit = voucher_data.get("total_debit", 0) or 0
        doc_total = sum(
            _extract_amount(d, d.get("document_type", ""))
            for d in document_extractions
        )
        tolerance = self.params.get("tolerance", 0.01)
        if abs(total_debit - doc_total) > tolerance:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding=(
                    f"凭证金额({total_debit})与附件合计({doc_total:.2f})不一致，"
                    f"差异{abs(total_debit - doc_total):.2f}"
                ),
                evidence=["voucher.total_debit", "attachments_total"],
            )
        return None


class AttachmentCount(Rule):
    rule_id = "attachment_count"
    display_name = "Attachment Count"
    description = "附件张数校验"
    severity = "medium"

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        att_count = voucher_data.get("attachments_count", 0) or 0
        actual = len(document_extractions)
        if att_count != actual:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding=f"凭证记录附件{att_count}张，实际识别{actual}张",
                evidence=[
                    "voucher.attachments_count",
                    f"document_extractions({actual})",
                ],
            )
        return None


class MatchIntegrity(Rule):
    rule_id = "match_integrity"
    display_name = "Match Integrity"
    description = "凭证行匹配完整性"
    severity = "low"

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        unmatched_entries = [m for m in matches if m.get("match_type") == "unmatched"]
        if unmatched_entries:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding=f"{len(unmatched_entries)}条凭证行未匹配到单据实例",
                evidence=[
                    f"unmatched_entry_{m['voucher_entry_index']}"
                    for m in unmatched_entries
                ],
            )
        return None


class DateReasonableness(Rule):
    rule_id = "date_reasonableness"
    display_name = "Date Reasonableness"
    description = "日期合理性校验"
    severity = "medium"
    params = {"max_days_diff": 365}

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        voucher_date = voucher_data.get("date")
        if not voucher_date:
            return None

        max_days = self.params.get("max_days_diff", 365)

        for d in document_extractions:
            doc_date = (
                d.get("issue_date")
                or d.get("transaction_date")
                or d.get("flight_date")
                or d.get("travel_date")
                or d.get("sale_date")
            )
            if doc_date:
                try:
                    vd = datetime.fromisoformat(str(voucher_date)[:10])
                    dd = datetime.fromisoformat(str(doc_date)[:10])
                    diff_days = abs((vd - dd).days)
                    if diff_days > max_days:
                        return RuleResult(
                            rule_id=self.rule_id,
                            rule_name=self.display_name,
                            status="warn",
                            severity=self.severity,
                            finding=(
                                f"凭证日期({voucher_date})与附件日期({doc_date})"
                                f"相差{diff_days}天，超过一年"
                            ),
                            evidence=[
                                "voucher.date",
                                f"document.{d.get('document_type', '')}.date",
                            ],
                        )
                except (ValueError, TypeError):
                    pass
        return None


_KEY_FIELDS_BY_TYPE: dict[str, list[str]] = {
    "增值税发票": ["invoice_code", "invoice_number", "total_with_tax"],
    "增值税专用发票": ["invoice_code", "invoice_number", "total_with_tax"],
    "增值税普通发票": ["invoice_code", "invoice_number", "total_with_tax"],
    "银行电子回单": ["amount", "transaction_date"],
    "航空运输电子客票行程单": ["ticket_number", "total_amount"],
    "铁路电子客票": ["ticket_number", "total_amount"],
    "住宿费发票": ["invoice_number", "total_with_tax"],
    "银行对账单": ["account_number", "period_start", "period_end"],
}


class FieldCompleteness(Rule):
    rule_id = "field_completeness"
    display_name = "Field Completeness"
    description = "关键字段完整性校验"
    severity = "low"

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        all_findings: list[str] = []
        all_evidence: list[str] = []
        for d in document_extractions:
            doc_type = d.get("document_type", "")
            key_fields = _KEY_FIELDS_BY_TYPE.get(doc_type, [])
            missing = [f for f in key_fields if not d.get(f)]
            if missing:
                all_findings.append(f"「{doc_type}」缺少: {', '.join(missing)}")
                all_evidence.extend(f"document.{f}" for f in missing)
        if all_findings:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding="; ".join(all_findings),
                evidence=all_evidence,
            )
        return None


class AmountReasonableness(Rule):
    rule_id = "amount_reasonableness"
    display_name = "Amount Reasonableness"
    description = "金额合理性校验"
    severity = "medium"
    params = {"single_invoice_limit": 1_000_000}

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        limit = self.params.get("single_invoice_limit", 1_000_000)
        invoice_types = ("增值税发票", "增值税专用发票", "增值税普通发票")
        all_findings: list[str] = []
        all_evidence: list[str] = []

        for d in document_extractions:
            amount = _extract_amount(d, d.get("document_type", ""))
            doc_type = d.get("document_type", "")

            if amount == 0:
                all_findings.append(f"「{doc_type}」金额为0，可能为未识别或空票据")
                all_evidence.append(f"document.{doc_type}.amount")
            elif doc_type in invoice_types and amount > limit:
                all_findings.append(f"「{doc_type}」金额({amount:.2f})超过{limit / 10000:.0f}万元")
                all_evidence.append(f"document.{doc_type}.amount")

        if all_findings:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding="; ".join(all_findings),
                evidence=all_evidence,
            )
        return None


class CounterpartyConsistency(Rule):
    rule_id = "counterparty_consistency"
    display_name = "Counterparty Consistency"
    description = "交易对手一致性校验"
    severity = "medium"

    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        voucher_counterparty = voucher_data.get("counterparty") or voucher_data.get(
            "supplier_name"
        )
        if not voucher_counterparty:
            return None

        all_findings: list[str] = []
        all_evidence: list[str] = []
        for d in document_extractions:
            seller = d.get("seller")
            doc_counterparty = (
                (seller.get("name") if isinstance(seller, dict) else None)
                or d.get("opposite_name")
                or d.get("airline")
            )
            if (
                doc_counterparty
                and voucher_counterparty not in doc_counterparty
                and doc_counterparty not in voucher_counterparty
            ):
                all_findings.append(
                    f"凭证对方({voucher_counterparty})≠附件对方({doc_counterparty})"
                )
                all_evidence.append(
                    f"document.{d.get('document_type', '')}.counterparty"
                )

        if all_findings:
            return RuleResult(
                rule_id=self.rule_id,
                rule_name=self.display_name,
                status="warn",
                severity=self.severity,
                finding="; ".join(all_findings),
                evidence=["voucher.counterparty"] + all_evidence,
            )
        return None


class HeaderCompleteness(VoucherInstanceRule):
    rule_id = "header_completeness"
    display_name = "Header Completeness"
    description = "凭证头字段完整性(实例级)"
    severity = "medium"

    async def evaluate(
        self,
        db: AsyncSession,
        task_id: str,
    ) -> list[RuleResult]:
        from app.models.voucher import VoucherInstance

        results: list[RuleResult] = []
        vi_result = await db.execute(
            select(VoucherInstance).where(VoucherInstance.task_id == task_id)
        )
        for inst in vi_result.scalars().all():
            total_debit = inst.total_debit or 0
            total_credit = inst.total_credit or 0

            # Balance check per instance
            if abs(total_debit - total_credit) > 0.01:
                results.append(
                    RuleResult(
                        rule_id=self.rule_id,
                        rule_name=f"{self.display_name} - Balance",
                        status="fail",
                        severity="high",
                        finding=(
                            f"凭证 {inst.voucher_no or inst.id} "
                            f"借方({total_debit}) ≠ 贷方({total_credit})，"
                            f"差异{abs(total_debit - total_credit):.2f}"
                        ),
                        evidence=[
                            f"voucher_instance.{inst.id}.total_debit",
                            f"voucher_instance.{inst.id}.total_credit",
                        ],
                    )
                )

            # Header field completeness
            missing = []
            if not inst.voucher_no:
                missing.append("凭证号")
            if not inst.voucher_date:
                missing.append("凭证日期")
            if missing:
                results.append(
                    RuleResult(
                        rule_id=self.rule_id,
                        rule_name=f"{self.display_name} - Fields",
                        status="warn",
                        severity=self.severity,
                        finding=f"凭证实例 {inst.id} 缺少: {', '.join(missing)}",
                        evidence=[
                            f"voucher_instance.{inst.id}.{f}"
                            for f in ("voucher_no", "voucher_date")
                            if not getattr(inst, f, None)
                        ],
                    )
                )

        return results
