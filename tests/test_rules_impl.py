from __future__ import annotations

import pytest

from app.rules.impl import (
    AmountConsistency,
    AmountReasonableness,
    AttachmentCount,
    BalanceCheck,
    CounterpartyConsistency,
    DateReasonableness,
    DuplicateDetection,
    FieldCompleteness,
    HeaderCompleteness,
    MatchIntegrity,
)
from app.rules.base import RuleResult


# ---------------------------------------------------------------------------
# BalanceCheck
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_balance_check_pass():
    rule = BalanceCheck()
    result = await rule.evaluate(
        None, "x", {"total_debit": 100.0, "total_credit": 100.0}, [], []
    )
    assert result is not None
    assert result.status == "pass"


@pytest.mark.asyncio
async def test_balance_check_fail():
    rule = BalanceCheck()
    result = await rule.evaluate(
        None, "x", {"total_debit": 100.0, "total_credit": 90.0}, [], []
    )
    assert result.status == "fail"


@pytest.mark.asyncio
async def test_balance_check_within_tolerance():
    rule = BalanceCheck()
    result = await rule.evaluate(
        None, "x", {"total_debit": 100.0, "total_credit": 100.005}, [], []
    )
    assert result.status == "pass"


@pytest.mark.asyncio
async def test_balance_check_handles_none_values():
    rule = BalanceCheck()
    result = await rule.evaluate(
        None, "x", {"total_debit": None, "total_credit": None}, [], []
    )
    assert result.status == "pass"


# ---------------------------------------------------------------------------
# DuplicateDetection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_duplicate_detection_finds_duplicates():
    rule = DuplicateDetection()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [
            {"extraction_id": "ext_1"},
            {"extraction_id": "ext_1"},
        ],
        [],
    )
    assert result is not None
    assert result.status == "fail"


@pytest.mark.asyncio
async def test_duplicate_detection_no_duplicates():
    rule = DuplicateDetection()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [
            {"extraction_id": "ext_1"},
            {"extraction_id": "ext_2"},
        ],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_duplicate_detection_empty_extractions():
    rule = DuplicateDetection()
    result = await rule.evaluate(None, "x", {}, [], [])
    assert result is None


# ---------------------------------------------------------------------------
# AmountConsistency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_amount_consistency_match():
    rule = AmountConsistency()
    result = await rule.evaluate(
        None,
        "x",
        {"total_debit": 150.0},
        [
            {"document_type": "增值税发票", "total_with_tax": 100.0},
            {"document_type": "增值税发票", "total_with_tax": 50.0},
        ],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_amount_consistency_mismatch():
    rule = AmountConsistency()
    result = await rule.evaluate(
        None,
        "x",
        {"total_debit": 200.0},
        [
            {"document_type": "增值税发票", "total_with_tax": 100.0},
        ],
        [],
    )
    assert result is not None
    assert result.status == "warn"


# ---------------------------------------------------------------------------
# AttachmentCount
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_attachment_count_match():
    rule = AttachmentCount()
    result = await rule.evaluate(
        None,
        "x",
        {"attachments_count": 2},
        [{"id": 1}, {"id": 2}],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_attachment_count_mismatch():
    rule = AttachmentCount()
    result = await rule.evaluate(
        None,
        "x",
        {"attachments_count": 3},
        [{"id": 1}],
        [],
    )
    assert result is not None
    assert result.status == "warn"


# ---------------------------------------------------------------------------
# MatchIntegrity
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_match_integrity_no_unmatched():
    rule = MatchIntegrity()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [],
        [{"match_type": "exact", "voucher_entry_index": 0}],
    )
    assert result is None


@pytest.mark.asyncio
async def test_match_integrity_has_unmatched():
    rule = MatchIntegrity()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [],
        [{"match_type": "unmatched", "voucher_entry_index": 1}],
    )
    assert result is not None
    assert result.status == "warn"


# ---------------------------------------------------------------------------
# DateReasonableness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_date_reasonableness_within_range():
    rule = DateReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {"date": "2024-06-01"},
        [{"document_type": "增值税发票", "issue_date": "2024-06-15"}],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_date_reasonableness_exceeds_year():
    rule = DateReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {"date": "2024-01-01"},
        [{"document_type": "增值税发票", "issue_date": "2026-01-01"}],
        [],
    )
    assert result is not None
    assert result.status == "warn"


@pytest.mark.asyncio
async def test_date_reasonableness_no_voucher_date():
    rule = DateReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "增值税发票", "issue_date": "2024-01-01"}],
        [],
    )
    assert result is None


# ---------------------------------------------------------------------------
# FieldCompleteness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_field_completeness_all_present():
    rule = FieldCompleteness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [
            {
                "document_type": "增值税发票",
                "invoice_code": "123",
                "invoice_number": "456",
                "total_with_tax": 100.0,
            }
        ],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_field_completeness_missing_fields():
    rule = FieldCompleteness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [
            {
                "document_type": "增值税发票",
                "invoice_code": "123",
            }
        ],
        [],
    )
    assert result is not None
    assert result.status == "warn"


@pytest.mark.asyncio
async def test_field_completeness_unknown_type():
    rule = FieldCompleteness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "未知类型"}],
        [],
    )
    assert result is None


# ---------------------------------------------------------------------------
# AmountReasonableness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_amount_reasonableness_zero_amount():
    rule = AmountReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "增值税发票", "total_with_tax": 0}],
        [],
    )
    assert result is not None
    assert result.status == "warn"


@pytest.mark.asyncio
async def test_amount_reasonableness_exceeds_limit():
    rule = AmountReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "增值税发票", "total_with_tax": 2_000_000}],
        [],
    )
    assert result is not None
    assert result.status == "warn"


@pytest.mark.asyncio
async def test_amount_reasonableness_ok():
    rule = AmountReasonableness()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "增值税发票", "total_with_tax": 5000.0}],
        [],
    )
    assert result is None


# ---------------------------------------------------------------------------
# CounterpartyConsistency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_counterparty_consistency_match():
    rule = CounterpartyConsistency()
    result = await rule.evaluate(
        None,
        "x",
        {"counterparty": "A公司"},
        [{"document_type": "增值税发票", "seller": {"name": "A公司"}}],
        [],
    )
    assert result is None


@pytest.mark.asyncio
async def test_counterparty_consistency_mismatch():
    rule = CounterpartyConsistency()
    result = await rule.evaluate(
        None,
        "x",
        {"counterparty": "A公司"},
        [{"document_type": "增值税发票", "seller": {"name": "B公司"}}],
        [],
    )
    assert result is not None
    assert result.status == "warn"


@pytest.mark.asyncio
async def test_counterparty_consistency_no_voucher_counterparty():
    rule = CounterpartyConsistency()
    result = await rule.evaluate(
        None,
        "x",
        {},
        [{"document_type": "增值税发票", "seller": {"name": "B公司"}}],
        [],
    )
    assert result is None


# ---------------------------------------------------------------------------
# HeaderCompleteness (VoucherInstanceRule)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_header_completeness_balance_imbalance(db_session):
    from app.models.voucher import VoucherInstance

    inst = VoucherInstance(
        task_id="task-x",
        source_file_id="file-1",
        voucher_no="记-001",
        voucher_date="2024-01-15",
        total_debit=100.0,
        total_credit=90.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()

    rule = HeaderCompleteness()
    results = await rule.evaluate(db_session, "task-x")
    assert any(r.status == "fail" for r in results)
    assert any("Balance" in r.rule_name for r in results)


@pytest.mark.asyncio
async def test_header_completeness_missing_fields(db_session):
    from app.models.voucher import VoucherInstance

    inst = VoucherInstance(
        task_id="task-x",
        source_file_id="file-1",
        voucher_no=None,
        voucher_date=None,
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()

    rule = HeaderCompleteness()
    results = await rule.evaluate(db_session, "task-x")
    assert any(r.status == "warn" and "Fields" in r.rule_name for r in results)


@pytest.mark.asyncio
async def test_header_completeness_all_ok(db_session):
    from app.models.voucher import VoucherInstance

    inst = VoucherInstance(
        task_id="task-x",
        source_file_id="file-1",
        voucher_no="记-001",
        voucher_date="2024-01-15",
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()

    rule = HeaderCompleteness()
    results = await rule.evaluate(db_session, "task-x")
    assert results == []
