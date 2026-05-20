from __future__ import annotations

from app.models.voucher import VoucherInstance, VoucherLine


def test_voucher_instance_fields():
    inst = VoucherInstance(
        task_id="task-1",
        source_file_id="file-1",
        voucher_no="记-001",
        voucher_date="2026-05-20",
        summary="支付测试款",
        total_debit=100.0,
        total_credit=100.0,
        currency="CNY",
        page_start=1,
        page_end=1,
        confidence=0.92,
        review_status="accepted",
        raw_text="记账凭证 记-001",
        model_version="test-model",
        prompt_version="test-prompt",
        schema_version="voucher.v1",
    )
    assert inst.task_id == "task-1"
    assert inst.voucher_no == "记-001"
    assert inst.total_debit == 100.0


def test_voucher_line_fields():
    line = VoucherLine(
        task_id="task-1",
        voucher_instance_id="vi1",
        line_no=1,
        summary="支付测试款",
        account_code="6602",
        account_name="管理费用",
        debit_amount=100.0,
        credit_amount=0.0,
        counterparty="测试供应商",
        confidence=0.9,
        review_status="accepted",
        evidence_refs_json="[]",
    )
    assert line.voucher_instance_id == "vi1"
    assert line.debit_amount == 100.0
    assert line.credit_amount == 0.0
    assert line.line_no == 1
