from __future__ import annotations

import pytest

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


@pytest.mark.asyncio
async def test_list_task_vouchers_api(client, auth_headers, db_session):
    from app.models.voucher import VoucherInstance, VoucherLine

    resp = await client.post(
        "/api/v1/tasks",
        json={"project_name": "voucher api test", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = resp.json()["data"]["task_id"]

    inst = VoucherInstance(task_id=task_id, source_file_id="file-1", voucher_no="记-001", review_status="pending")
    db_session.add(inst)
    await db_session.flush()
    line = VoucherLine(task_id=task_id, voucher_instance_id=inst.id, line_no=1, debit_amount=100.0, credit_amount=0.0, review_status="pending")
    db_session.add(line)
    await db_session.commit()

    resp = await client.get(f"/api/v1/tasks/{task_id}/vouchers", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["voucher_no"] == "记-001"
    assert "raw_text" in data["items"][0]
    assert data["items"][0]["lines"][0]["line_no"] == 1
    assert "evidence_refs" in data["items"][0]["lines"][0]


@pytest.mark.asyncio
async def test_list_task_vouchers_empty(client, auth_headers):
    resp = await client.post(
        "/api/v1/tasks",
        json={"project_name": "empty voucher test"},
        headers=auth_headers,
    )
    task_id = resp.json()["data"]["task_id"]

    resp = await client.get(f"/api/v1/tasks/{task_id}/vouchers", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.asyncio
async def test_create_voucher_from_extraction_payload(db_session):
    from app.services.voucher import create_voucher_from_extraction, list_task_voucher_instances

    payload = {
        "voucher_number": "记-002",
        "date": "2026-05-20",
        "summary": "报销差旅费",
        "total_debit": 300.0,
        "total_credit": 300.0,
        "currency": "CNY",
        "entries": [
            {
                "line_no": 1,
                "summary": "差旅费",
                "account_code": "6602",
                "account_name": "管理费用",
                "debit_amount": 300.0,
                "credit_amount": 0.0,
                "counterparty": "员工A",
            },
            {
                "line_no": 2,
                "summary": "银行存款",
                "account_code": "1002",
                "account_name": "银行存款",
                "debit_amount": 0.0,
                "credit_amount": 300.0,
            },
        ],
    }

    inst = await create_voucher_from_extraction(
        db_session,
        task_id="task-1",
        source_file_id="file-1",
        extracted=payload,
        raw_text='{"voucher_number": "记-002"}',
        model_version="mock",
        prompt_version="voucher.v1",
        schema_version="voucher.v1",
    )
    await db_session.flush()

    rows = await list_task_voucher_instances(db_session, "task-1")
    assert inst.voucher_no == "记-002"
    assert len(rows) == 1
    assert len(rows[0][1]) == 2
