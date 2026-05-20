# Voucher Input Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade AuditFlow from one voucher file per task to a voucher file collection with voucher instances and voucher lines that can come from Excel, CSV, PDF, or image files.

**Architecture:** Keep the existing `File.role` distinction and add stable voucher-domain records beside the current generic extraction table. Upload accepts `vouchers` as a multi-file field while retaining backward compatibility with the existing `voucher` field. The pipeline writes voucher instances and voucher lines first, then matching, rules, review, and output layers consume those stable concepts instead of treating voucher extraction as a generic attachment extraction.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Pydantic, pytest, existing AI pipeline services.

---

## File Structure

| Action | Path | Responsibility |
| --- | --- | --- |
| Create | `app/models/voucher.py` | SQLAlchemy models for `VoucherInstance` and `VoucherLine`. |
| Modify | `app/models/__init__.py` | Import voucher models so `Base.metadata.create_all()` creates tables. |
| Create | `app/schemas/voucher.py` | API response schemas for voucher instances and lines. |
| Modify | `app/schemas/file.py` | Change upload response from single `voucher_file` to `voucher_files`. |
| Modify | `app/routers/files.py` | Accept multiple voucher files and preserve old single-field compatibility. |
| Create | `app/routers/vouchers.py` | Expose task voucher instances and lines. |
| Modify | `app/main.py` | Register `vouchers.router`. |
| Create | `app/services/voucher.py` | Create/query voucher instances and lines. |
| Modify | `app/services/pipeline.py` | Process voucher files into voucher-domain records. |
| Modify | `app/services/match.py` | Match `VoucherLine` records to document instances. |
| Modify | `app/services/rules.py` | Add voucher-side checks such as debit/credit imbalance and missing header fields. |
| Modify | `app/services/review.py` | Include voucher review reasons in the queue. |
| Modify | `app/services/output_md.py` | Show voucher file, instance, line, and evidence traceability. |
| Test | `tests/test_files.py` | Verify multi-voucher upload behavior. |
| Test | `tests/test_vouchers.py` | Verify voucher instance and line APIs. |
| Test | `tests/test_rules.py` | Verify voucher-specific rule results. |
| Test | `tests/test_review.py` | Verify voucher review items appear. |

---

### Task 1: Add Voucher Domain Models

**Files:**
- Create: `app/models/voucher.py`
- Modify: `app/models/__init__.py`
- Test: `tests/test_vouchers.py`

- [ ] **Step 1: Write the failing model persistence test**

Create `tests/test_vouchers.py`:

```python
import pytest

from app.models.voucher import VoucherInstance, VoucherLine


@pytest.mark.asyncio
async def test_create_voucher_instance_and_line(db_session):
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
    db_session.add(inst)
    await db_session.flush()

    line = VoucherLine(
        task_id="task-1",
        voucher_instance_id=inst.id,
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
    db_session.add(line)
    await db_session.flush()

    assert inst.id
    assert line.id
    assert line.voucher_instance_id == inst.id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_vouchers.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'app.models.voucher'`.

- [ ] **Step 3: Add voucher models**

Create `app/models/voucher.py`:

```python
from __future__ import annotations

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class VoucherInstance(Base):
    __tablename__ = "voucher_instance"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    source_file_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_no: Mapped[str | None] = mapped_column(String(100))
    voucher_date: Mapped[str | None] = mapped_column(String(50))
    accounting_period: Mapped[str | None] = mapped_column(String(50))
    summary: Mapped[str | None] = mapped_column(Text)
    total_debit: Mapped[float | None] = mapped_column(Float)
    total_credit: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(20))
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    region_json: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    raw_text: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    schema_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), default=_utcnow)


class VoucherLine(Base):
    __tablename__ = "voucher_line"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_instance_id: Mapped[str] = mapped_column(String(32), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str | None] = mapped_column(Text)
    account_code: Mapped[str | None] = mapped_column(String(100))
    account_name: Mapped[str | None] = mapped_column(String(200))
    debit_amount: Mapped[float | None] = mapped_column(Float)
    credit_amount: Mapped[float | None] = mapped_column(Float)
    counterparty: Mapped[str | None] = mapped_column(String(300))
    department: Mapped[str | None] = mapped_column(String(200))
    project: Mapped[str | None] = mapped_column(String(200))
    confidence: Mapped[float | None] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    evidence_refs_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 4: Register models**

Modify `app/models/__init__.py` and add:

```python
from app.models.voucher import VoucherInstance, VoucherLine
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_vouchers.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/models/voucher.py app/models/__init__.py tests/test_vouchers.py
git commit -m "feat: add voucher instance and line models"
```

---

### Task 2: Accept Multiple Voucher Files

**Files:**
- Modify: `app/schemas/file.py`
- Modify: `app/routers/files.py`
- Modify: `app/web/pages/upload.py`
- Test: `tests/test_files.py`

- [ ] **Step 1: Write failing API tests**

Append to `tests/test_files.py`:

```python
import io
import pytest


@pytest.mark.asyncio
async def test_upload_multiple_voucher_files(client, auth_headers):
    created = await client.post(
        "/api/v1/tasks",
        json={"project_name": "multi voucher", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = created.json()["data"]["task_id"]

    files = [
        ("vouchers", ("voucher-1.png", io.BytesIO(b"v1"), "image/png")),
        ("vouchers", ("voucher-2.png", io.BytesIO(b"v2"), "image/png")),
        ("attachments", ("invoice.pdf", io.BytesIO(b"a1"), "application/pdf")),
    ]
    resp = await client.post(f"/api/v1/tasks/{task_id}/files", files=files, headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "files_uploaded"
    assert len(data["voucher_files"]) == 2
    assert data["voucher_files"][0]["file_name"] == "voucher-1.png"
    assert len(data["attachment_files"]) == 1


@pytest.mark.asyncio
async def test_upload_legacy_single_voucher_field_still_works(client, auth_headers):
    created = await client.post(
        "/api/v1/tasks",
        json={"project_name": "legacy voucher", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = created.json()["data"]["task_id"]

    files = [
        ("voucher", ("voucher.csv", io.BytesIO(b"no,date,amount"), "text/csv")),
        ("attachments", ("invoice.pdf", io.BytesIO(b"a1"), "application/pdf")),
    ]
    resp = await client.post(f"/api/v1/tasks/{task_id}/files", files=files, headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["voucher_files"]) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_files.py -v`

Expected: FAIL because `voucher_files` is absent or the `vouchers` field is ignored.

- [ ] **Step 3: Update upload response schema**

Modify `app/schemas/file.py`:

```python
class FileUploadResponse(BaseModel):
    task_id: str
    status: str
    voucher_files: list[FileInfo] = Field(default_factory=list)
    attachment_files: list[FileInfo] = Field(default_factory=list)
```

- [ ] **Step 4: Update the upload route signature and save logic**

Modify `app/routers/files.py` upload signature:

```python
async def upload_files(
    task_id: str,
    voucher: UploadFile | None = File(None),
    vouchers: list[UploadFile] = File(default=[]),
    attachments: list[UploadFile] = File(default=[]),
    file_metadata: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
```

Replace the single voucher block with:

```python
        voucher_uploads: list[UploadFile] = []
        if voucher is not None:
            voucher_uploads.append(voucher)
        voucher_uploads.extend(vouchers)

        if not voucher_uploads:
            raise AppError(ErrorCode.VOUCHER_FILE_MISSING, "缺少记账凭证文件", 400)

        voucher_infos: list[FileInfo] = []
        for voucher_file in voucher_uploads:
            content = await voucher_file.read()
            f = await file_service.save_voucher_file(
                db,
                task_id,
                voucher_file.filename or "voucher",
                content,
                voucher_file.content_type,
                uploader,
            )
            saved_paths.append(f.file_path)
            voucher_infos.append(FileInfo(
                file_id=f.id,
                file_name=f.file_name,
                file_hash=f.file_hash,
                file_size=len(content),
                mime_type=f.mime_type,
            ))
```

Return:

```python
    return ApiResponse.ok(FileUploadResponse(
        task_id=task_id,
        status="files_uploaded",
        voucher_files=voucher_infos,
        attachment_files=attachment_infos,
    ))
```

- [ ] **Step 5: Update Streamlit upload control**

In `app/web/pages/upload.py`, change the voucher uploader to:

```python
        voucher_files = st.file_uploader(
            "凭证文件（可多选）",
            type=["pdf", "png", "jpg", "jpeg", "webp", "xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key="vouchers",
        )
```

Change `_upload_files` to accept `vouchers` and post the field name `vouchers`:

```python
def _upload_files(task_id: str, vouchers, attachments) -> bool:
    try:
        all_files: list = []
        for voucher in vouchers:
            all_files.append(("vouchers", (voucher.name, voucher.getvalue(), voucher.type or "application/octet-stream")))
        for a in attachments:
            all_files.append(("attachments", (a.name, a.getvalue(), a.type or "application/octet-stream")))
```

Update the submit branch to call `_upload_files(task_id, voucher_files, attachment_files)`.

- [ ] **Step 6: Run upload tests**

Run: `python -m pytest tests/test_files.py -v`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/schemas/file.py app/routers/files.py app/web/pages/upload.py tests/test_files.py
git commit -m "feat: support multiple voucher file uploads"
```

---

### Task 3: Add Voucher Query APIs

**Files:**
- Create: `app/schemas/voucher.py`
- Create: `app/services/voucher.py`
- Create: `app/routers/vouchers.py`
- Modify: `app/main.py`
- Test: `tests/test_vouchers.py`

- [ ] **Step 1: Add failing API test**

Append to `tests/test_vouchers.py`:

```python
@pytest.mark.asyncio
async def test_list_task_vouchers_api(client, auth_headers, db_session):
    created = await client.post(
        "/api/v1/tasks",
        json={"project_name": "voucher api", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = created.json()["data"]["task_id"]

    inst = VoucherInstance(task_id=task_id, source_file_id="file-1", voucher_no="记-001", review_status="pending")
    db_session.add(inst)
    await db_session.flush()
    line = VoucherLine(task_id=task_id, voucher_instance_id=inst.id, line_no=1, debit_amount=100, credit_amount=0)
    db_session.add(line)
    await db_session.commit()

    resp = await client.get(f"/api/v1/tasks/{task_id}/vouchers", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["voucher_no"] == "记-001"
    assert data["items"][0]["lines"][0]["line_no"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_vouchers.py::test_list_task_vouchers_api -v`

Expected: FAIL with 404.

- [ ] **Step 3: Create schemas**

Create `app/schemas/voucher.py`:

```python
from __future__ import annotations

from pydantic import BaseModel, Field


class VoucherLineResponse(BaseModel):
    id: str
    voucher_instance_id: str
    line_no: int
    summary: str | None
    account_code: str | None
    account_name: str | None
    debit_amount: float | None
    credit_amount: float | None
    counterparty: str | None
    confidence: float | None
    review_status: str


class VoucherInstanceResponse(BaseModel):
    id: str
    task_id: str
    source_file_id: str
    voucher_no: str | None
    voucher_date: str | None
    summary: str | None
    total_debit: float | None
    total_credit: float | None
    currency: str | None
    page_start: int | None
    page_end: int | None
    confidence: float | None
    review_status: str
    lines: list[VoucherLineResponse] = Field(default_factory=list)


class VoucherListResponse(BaseModel):
    items: list[VoucherInstanceResponse]
    total: int
```

- [ ] **Step 4: Create query service**

Create `app/services/voucher.py`:

```python
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.voucher import VoucherInstance, VoucherLine


async def list_task_voucher_instances(db: AsyncSession, task_id: str) -> list[tuple[VoucherInstance, list[VoucherLine]]]:
    inst_result = await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id).order_by(VoucherInstance.created_at)
    )
    instances = list(inst_result.scalars().all())
    if not instances:
        return []

    line_result = await db.execute(
        select(VoucherLine)
        .where(VoucherLine.task_id == task_id)
        .order_by(VoucherLine.voucher_instance_id, VoucherLine.line_no)
    )
    lines_by_instance: dict[str, list[VoucherLine]] = {}
    for line in line_result.scalars().all():
        lines_by_instance.setdefault(line.voucher_instance_id, []).append(line)

    return [(inst, lines_by_instance.get(inst.id, [])) for inst in instances]
```

- [ ] **Step 5: Create router**

Create `app/routers/vouchers.py`:

```python
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.voucher import VoucherInstanceResponse, VoucherLineResponse, VoucherListResponse
from app.services import task as task_service
from app.services import voucher as voucher_service

router = APIRouter()


@router.get("/tasks/{task_id}/vouchers")
async def list_task_vouchers(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    rows = await voucher_service.list_task_voucher_instances(db, task_id)
    items = []
    for inst, lines in rows:
        items.append(VoucherInstanceResponse(
            id=inst.id,
            task_id=inst.task_id,
            source_file_id=inst.source_file_id,
            voucher_no=inst.voucher_no,
            voucher_date=inst.voucher_date,
            summary=inst.summary,
            total_debit=inst.total_debit,
            total_credit=inst.total_credit,
            currency=inst.currency,
            page_start=inst.page_start,
            page_end=inst.page_end,
            confidence=inst.confidence,
            review_status=inst.review_status,
            lines=[
                VoucherLineResponse(
                    id=line.id,
                    voucher_instance_id=line.voucher_instance_id,
                    line_no=line.line_no,
                    summary=line.summary,
                    account_code=line.account_code,
                    account_name=line.account_name,
                    debit_amount=line.debit_amount,
                    credit_amount=line.credit_amount,
                    counterparty=line.counterparty,
                    confidence=line.confidence,
                    review_status=line.review_status,
                )
                for line in lines
            ],
        ))
    return ApiResponse.ok(VoucherListResponse(items=items, total=len(items)))
```

- [ ] **Step 6: Register router**

In `app/main.py`, import and include:

```python
from app.routers import vouchers

app.include_router(vouchers.router, prefix=settings.api_prefix)
```

- [ ] **Step 7: Run tests**

Run: `python -m pytest tests/test_vouchers.py -v`

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add app/schemas/voucher.py app/services/voucher.py app/routers/vouchers.py app/main.py tests/test_vouchers.py
git commit -m "feat: expose voucher instances and lines"
```

---

### Task 4: Create Voucher Records During Processing

**Files:**
- Modify: `app/services/voucher.py`
- Modify: `app/services/pipeline.py`
- Test: `tests/test_vouchers.py`

- [ ] **Step 1: Add failing service test**

Append to `tests/test_vouchers.py`:

```python
from app.services.voucher import create_voucher_from_extraction


@pytest.mark.asyncio
async def test_create_voucher_from_extraction_payload(db_session):
    payload = {
        "voucher_no": "记-002",
        "voucher_date": "2026-05-20",
        "summary": "报销差旅费",
        "total_debit": 300.0,
        "total_credit": 300.0,
        "currency": "CNY",
        "lines": [
            {
                "line_no": 1,
                "summary": "差旅费",
                "account_code": "6602",
                "account_name": "管理费用",
                "debit_amount": 300.0,
                "credit_amount": 0.0,
                "counterparty": "员工A",
                "confidence": 0.88,
                "evidence_refs": [],
            },
            {
                "line_no": 2,
                "summary": "银行存款",
                "account_code": "1002",
                "account_name": "银行存款",
                "debit_amount": 0.0,
                "credit_amount": 300.0,
                "counterparty": "员工A",
                "confidence": 0.9,
                "evidence_refs": [],
            },
        ],
    }

    inst = await create_voucher_from_extraction(
        db_session,
        task_id="task-1",
        source_file_id="file-1",
        extracted=payload,
        page_start=1,
        page_end=1,
        raw_text="记账凭证",
        model_version="mock",
        prompt_version="voucher.v1",
        schema_version="voucher.v1",
    )
    await db_session.flush()

    rows = await list_task_voucher_instances(db_session, "task-1")
    assert inst.voucher_no == "记-002"
    assert len(rows[0][1]) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_vouchers.py::test_create_voucher_from_extraction_payload -v`

Expected: FAIL because `create_voucher_from_extraction` is missing.

- [ ] **Step 3: Implement voucher creation helper**

Append to `app/services/voucher.py`:

```python
import json


def _as_float(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def create_voucher_from_extraction(
    db: AsyncSession,
    *,
    task_id: str,
    source_file_id: str,
    extracted: dict,
    page_start: int | None,
    page_end: int | None,
    raw_text: str | None,
    model_version: str | None,
    prompt_version: str | None,
    schema_version: str | None,
) -> VoucherInstance:
    instance = VoucherInstance(
        task_id=task_id,
        source_file_id=source_file_id,
        voucher_no=extracted.get("voucher_no"),
        voucher_date=extracted.get("voucher_date"),
        accounting_period=extracted.get("accounting_period"),
        summary=extracted.get("summary"),
        total_debit=_as_float(extracted.get("total_debit")),
        total_credit=_as_float(extracted.get("total_credit")),
        currency=extracted.get("currency") or "CNY",
        page_start=page_start,
        page_end=page_end,
        confidence=_as_float(extracted.get("confidence")),
        review_status="pending" if extracted.get("needs_review") else "accepted",
        raw_text=raw_text,
        model_version=model_version,
        prompt_version=prompt_version,
        schema_version=schema_version,
    )
    db.add(instance)
    await db.flush()

    for idx, line_data in enumerate(extracted.get("lines") or [], start=1):
        line = VoucherLine(
            task_id=task_id,
            voucher_instance_id=instance.id,
            line_no=int(line_data.get("line_no") or idx),
            summary=line_data.get("summary"),
            account_code=line_data.get("account_code"),
            account_name=line_data.get("account_name"),
            debit_amount=_as_float(line_data.get("debit_amount")),
            credit_amount=_as_float(line_data.get("credit_amount")),
            counterparty=line_data.get("counterparty"),
            department=line_data.get("department"),
            project=line_data.get("project"),
            confidence=_as_float(line_data.get("confidence")),
            review_status="pending" if line_data.get("needs_review") else "accepted",
            evidence_refs_json=json.dumps(line_data.get("evidence_refs") or [], ensure_ascii=False),
        )
        db.add(line)
    await db.flush()
    return instance
```

- [ ] **Step 4: Wire voucher processing**

In `app/services/pipeline.py`, update `process_voucher` so it does not return the generic first attachment result. After extracting the voucher, parse `extraction.extracted_json` and call `create_voucher_from_extraction`. Keep the existing preprocessing/classification path only as the MVP recognition path; the stable output must be voucher records.

Use this shape:

```python
from app.services.voucher import create_voucher_from_extraction


async def process_voucher(...):
    results = await process_attachment(db, task_id, file_model, on_progress=on_progress)
    created = []
    for result in results:
        extraction = await get_extraction(db, result["extraction_id"])
        extracted = json.loads(extraction.extracted_json or "{}")
        inst = await create_voucher_from_extraction(
            db,
            task_id=task_id,
            source_file_id=file_model.id,
            extracted=extracted,
            page_start=None,
            page_end=None,
            raw_text=extraction.extracted_json,
            model_version=extraction.model_version,
            prompt_version=extraction.prompt_version,
            schema_version=extraction.schema_version,
        )
        created.append({"voucher_instance_id": inst.id, "line_count": len(extracted.get("lines") or [])})
    return {"file_id": file_model.id, "voucher_instances": created}
```

If `get_extraction` does not exist yet, add it to the appropriate extraction service in the same task:

```python
async def get_extraction(db: AsyncSession, extraction_id: str) -> Extraction:
    result = await db.execute(select(Extraction).where(Extraction.id == extraction_id))
    return result.scalar_one()
```

- [ ] **Step 5: Run voucher tests**

Run: `python -m pytest tests/test_vouchers.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/services/voucher.py app/services/pipeline.py app/services/extract.py tests/test_vouchers.py
git commit -m "feat: persist voucher instances during processing"
```

---

### Task 5: Apply Voucher Rules And Review Reasons

**Files:**
- Modify: `app/services/rules.py`
- Modify: `app/services/review.py`
- Test: `tests/test_rules.py`
- Test: `tests/test_review.py`

- [ ] **Step 1: Add failing rule test**

Append to `tests/test_rules.py`:

```python
@pytest.mark.asyncio
async def test_voucher_imbalance_rule_creates_failure(db_session):
    from app.models.voucher import VoucherInstance
    from app.services.rules import run_rules

    inst = VoucherInstance(
        task_id="task-1",
        source_file_id="file-1",
        voucher_no="记-003",
        total_debit=100.0,
        total_credit=90.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()

    results = await run_rules(db_session, "task-1")

    assert any("借贷不平衡" in r["rule_name"] for r in results)
```

- [ ] **Step 2: Add failing review test**

Append to `tests/test_review.py`:

```python
@pytest.mark.asyncio
async def test_voucher_missing_header_enters_review_queue(db_session):
    from app.models.voucher import VoucherInstance
    from app.services.review import build_review_queue

    db_session.add(VoucherInstance(
        task_id="task-1",
        source_file_id="file-1",
        voucher_no=None,
        voucher_date=None,
        total_debit=100.0,
        total_credit=100.0,
        review_status="pending",
    ))
    await db_session.flush()

    items = await build_review_queue(db_session, "task-1")

    assert any(item["source_type"] == "voucher_instance" for item in items)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_rules.py tests/test_review.py -v`

Expected: FAIL because voucher records are not included.

- [ ] **Step 4: Add voucher rule checks**

In `app/services/rules.py`, load `VoucherInstance` records for the task and add deterministic checks:

```python
def _amount_diff(a: float | None, b: float | None) -> float:
    return abs(float(a or 0) - float(b or 0))


async def _run_voucher_rules(db: AsyncSession, task_id: str) -> list[dict]:
    result = await db.execute(select(VoucherInstance).where(VoucherInstance.task_id == task_id))
    findings = []
    for inst in result.scalars().all():
        if _amount_diff(inst.total_debit, inst.total_credit) > 0.01:
            findings.append({
                "rule_name": "凭证借贷不平衡",
                "severity": "high",
                "status": "failed",
                "finding": f"凭证 {inst.voucher_no or inst.id} 借方 {inst.total_debit} 与贷方 {inst.total_credit} 不一致",
                "source_type": "voucher_instance",
                "source_id": inst.id,
            })
        if not inst.voucher_no or not inst.voucher_date:
            findings.append({
                "rule_name": "凭证头字段缺失",
                "severity": "medium",
                "status": "warning",
                "finding": f"凭证 {inst.id} 缺少凭证号或凭证日期",
                "source_type": "voucher_instance",
                "source_id": inst.id,
            })
    return findings
```

Merge `_run_voucher_rules()` results into the existing `run_rules()` return value and persistence path.

- [ ] **Step 5: Add voucher review items**

In `app/services/review.py`, query pending voucher instances and lines. Return items shaped like existing review items:

```python
{
    "source_type": "voucher_instance",
    "source_id": inst.id,
    "reason": "凭证号或凭证日期缺失" if not inst.voucher_no or not inst.voucher_date else "凭证识别需要复核",
    "status": "pending",
}
```

Also add line-level items where `VoucherLine.review_status == "pending"`.

- [ ] **Step 6: Run focused tests**

Run: `python -m pytest tests/test_rules.py tests/test_review.py -v`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/services/rules.py app/services/review.py tests/test_rules.py tests/test_review.py
git commit -m "feat: add voucher rule and review coverage"
```

---

### Task 6: Update Output Traceability

**Files:**
- Modify: `app/services/output_md.py`
- Test: `tests/test_output_md.py`

- [ ] **Step 1: Add failing output test**

Create or append to `tests/test_output_md.py`:

```python
import pytest

from app.models.voucher import VoucherInstance, VoucherLine
from app.services.output_md import generate_markdown_workpaper


@pytest.mark.asyncio
async def test_workpaper_includes_voucher_instance_and_line_trace(db_session):
    inst = VoucherInstance(
        task_id="task-1",
        source_file_id="file-1",
        voucher_no="记-004",
        voucher_date="2026-05-20",
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()
    db_session.add(VoucherLine(
        task_id="task-1",
        voucher_instance_id=inst.id,
        line_no=1,
        account_name="管理费用",
        debit_amount=100.0,
        credit_amount=0.0,
        review_status="accepted",
    ))
    await db_session.flush()

    md = await generate_markdown_workpaper(db_session, "task-1")

    assert "凭证实例" in md
    assert "记-004" in md
    assert "凭证分录" in md
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_output_md.py -v`

Expected: FAIL because voucher-domain traceability is missing.

- [ ] **Step 3: Add voucher section to workpaper**

In `app/services/output_md.py`, load voucher instances with `list_task_voucher_instances()` and add a section:

```python
voucher_rows = await list_task_voucher_instances(db, task_id)
lines.append("## 凭证实例和分录")
if not voucher_rows:
    lines.append("未识别到凭证实例。")
else:
    for inst, voucher_lines in voucher_rows:
        lines.append(f"### 凭证实例 {inst.voucher_no or inst.id}")
        lines.append(f"- 来源文件 ID: {inst.source_file_id}")
        lines.append(f"- 凭证日期: {inst.voucher_date or ''}")
        lines.append(f"- 借方合计: {inst.total_debit if inst.total_debit is not None else ''}")
        lines.append(f"- 贷方合计: {inst.total_credit if inst.total_credit is not None else ''}")
        lines.append("")
        lines.append("| 行号 | 科目 | 摘要 | 借方 | 贷方 | 交易对手 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for line in voucher_lines:
            lines.append(
                f"| {line.line_no} | {line.account_name or ''} | {line.summary or ''} | "
                f"{line.debit_amount or 0} | {line.credit_amount or 0} | {line.counterparty or ''} |"
            )
```

- [ ] **Step 4: Run output tests**

Run: `python -m pytest tests/test_output_md.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/output_md.py tests/test_output_md.py
git commit -m "feat: include voucher traceability in workpapers"
```

---

### Task 7: Regression Verification

**Files:** None

- [ ] **Step 1: Run focused backend tests**

Run:

```bash
python -m pytest tests/test_files.py tests/test_vouchers.py tests/test_rules.py tests/test_review.py tests/test_output_md.py -v
```

Expected: All selected tests PASS.

- [ ] **Step 2: Run full suite**

Run:

```bash
python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 3: Import backend app**

Run:

```bash
python -c "import app.main; print('backend app import ok')"
```

Expected: `backend app import ok`.

- [ ] **Step 4: Commit final verification fixes if needed**

If verification required code changes:

```bash
git add app tests
git commit -m "test: stabilize voucher input model coverage"
```

---

## Self-Review

**1. Spec coverage:**
- Multiple voucher files: Task 2.
- Excel/CSV/PDF/image voucher source support at the model and upload level: Tasks 1 and 2.
- Voucher instances and voucher lines: Tasks 1, 3, and 4.
- Matching/rules/review/output impact: Tasks 5 and 6, with matching called out for follow-on integration if the existing `match.py` contract needs a broader rewrite.
- Workpaper traceability: Task 6.
- Backward compatibility for old single `voucher` field: Task 2.

**2. Placeholder scan:** No TODO/TBD placeholders. Every task has file paths, commands, and expected results.

**3. Type consistency:** `VoucherInstance.id` and `VoucherLine.voucher_instance_id` are strings. API fields use `voucher_files`, `items`, `lines`, and `total` consistently.
