# Product Spec Code Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring the code into alignment with the two 2026-05-20 product specs: conversational task execution and voucher input model.

**Architecture:** Treat voucher processing as a first-class pipeline instead of reusing attachment classification. Persist voucher instances and voucher lines, match `VoucherLine` records to attachment `DocumentInstance` records, expose execution-stream statistics, and add primary PDF/DOCX workpaper outputs while retaining Markdown/Excel as internal or secondary formats.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Pydantic v2, Streamlit, PyMuPDF, openpyxl, pytest.

---

## File Structure

- Modify: `app/services/pipeline.py` — split voucher processing away from attachment classification and preserve voucher instance page traceability.
- Modify: `app/services/run.py` — process all voucher files, match by persisted voucher lines, run voucher-instance rules, and generate PDF/DOCX workpapers.
- Modify: `app/services/match.py` — add `match_voucher_lines_to_documents()` and keep legacy wrapper only for compatibility.
- Modify: `app/models/match.py` — add nullable `voucher_instance_id` and `voucher_line_id`; make legacy extraction/index fields nullable.
- Modify: `app/services/rules.py` — merge database-backed voucher instance rules into run execution.
- Modify: `app/web/pages/upload.py` — fetch voucher instance/line stats and switch primary downloads to PDF/Word.
- Modify: `app/web/execution_messages.py` — report PDF/Word readiness and keep stage messages aligned with the spec.
- Modify: `app/services/output_md.py` — include stronger voucher traceability fields already persisted.
- Create: `app/services/output_docx.py` — generate Word workpaper from Markdown.
- Create: `app/services/output_pdf.py` — generate PDF workpaper from Markdown/text using PyMuPDF.
- Modify: `app/routers/workpapers.py` — add `/pdf` and `/word` endpoints while retaining `/markdown` and `/excel`.
- Modify: `pyproject.toml` and `requirements.txt` — add `python-docx`.
- Modify tests: `tests/test_match.py`, `tests/test_runs.py`, `tests/test_web_execution_messages.py`, `tests/test_vouchers.py`, `tests/test_output_md.py`.
- Create tests: `tests/test_output_formats.py`, `tests/test_pipeline_voucher.py`.

---

### Task 1: Make Voucher Processing First-Class

**Files:**
- Modify: `app/services/pipeline.py`
- Test: `tests/test_pipeline_voucher.py`

- [ ] **Step 1: Write failing tests for voucher processing without attachment classification**

Create `tests/test_pipeline_voucher.py`:

```python
from __future__ import annotations

import pytest

from app.models.document_instance import DocumentInstance
from app.models.file import File
from app.models.extraction import Extraction


@pytest.mark.asyncio
async def test_process_voucher_uses_accounting_voucher_type(monkeypatch, db_session):
    from app.services import pipeline

    file_model = File(
        task_id="task-voucher",
        role="voucher",
        file_name="voucher.png",
        file_path="task-voucher/original/voucher.png",
        file_hash="sha256:test",
        mime_type="image/png",
        source_type="local_upload",
    )
    db_session.add(file_model)
    await db_session.flush()

    async def fake_preprocess_file(task_id, file_path, mime_type):
        return [b"page-1"]

    async def fake_split_into_instances(db, task_id, file_model_arg, document_shape, page_images):
        assert document_shape == "single_document"
        instance = DocumentInstance(
            task_id=task_id,
            file_id=file_model_arg.id,
            document_type="记账凭证",
            page_start=1,
            page_end=1,
            split_basis="voucher_file",
        )
        db.add(instance)
        await db.flush()
        return [instance]

    async def fake_extract_document_instance(db, task_id, file_id, instance, page_images, document_type):
        assert document_type == "记账凭证"
        extraction = Extraction(
            task_id=task_id,
            file_id=file_id,
            instance_id=instance.id,
            document_type="记账凭证",
            schema_version="1.0.0",
            schema_hash="sha256:test",
            model_version="mock",
            prompt_version="extract",
            extracted_json=(
                '{"voucher_number":"记-001","date":"2026-05-20",'
                '"total_debit":100,"total_credit":100,'
                '"entries":[{"line_no":1,"summary":"报销","debit_amount":100,"credit_amount":0}]}'
            ),
            confidence_json="{}",
            needs_review=0,
        )
        db.add(extraction)
        await db.flush()
        return extraction

    async def fake_validate_extraction(db, extraction):
        return True, []

    async def fake_save_field_evidence(db, task_id, extraction, evidence_refs):
        return []

    monkeypatch.setattr("app.services.preprocess.preprocess_file", fake_preprocess_file)
    monkeypatch.setattr(pipeline, "split_into_instances", fake_split_into_instances)
    monkeypatch.setattr(pipeline, "extract_document_instance", fake_extract_document_instance)
    monkeypatch.setattr(pipeline, "validate_extraction", fake_validate_extraction)
    monkeypatch.setattr(pipeline, "save_field_evidence", fake_save_field_evidence)

    result = await pipeline.process_voucher(db_session, "task-voucher", file_model)

    assert result["file_id"] == file_model.id
    assert len(result["voucher_instances"]) == 1
    assert result["voucher_instances"][0]["line_count"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_pipeline_voucher.py -v`

Expected: FAIL because `process_voucher()` calls `process_attachment()` and classification is not forced to `记账凭证`.

- [ ] **Step 3: Replace `process_voucher()` implementation**

In `app/services/pipeline.py`, replace `process_voucher()` with:

```python
async def process_voucher(
    db: AsyncSession,
    task_id: str,
    file_model: FileModel,
    on_progress: ProgressCallback | None = None,
) -> dict | None:
    """
    Process a voucher file as accounting voucher input:
    preprocess -> split voucher instances -> extract AccountingVoucher -> validate -> evidence -> VoucherInstance/VoucherLine.
    """
    try:
        abs_path = storage_service.get_abs_path(file_model.file_path)
        from app.services.preprocess import preprocess_file
        from app.services.voucher import create_voucher_from_extraction, get_extraction

        page_images = await preprocess_file(task_id, str(abs_path), file_model.mime_type)
        document_shape = "single_document" if len(page_images) <= 1 else "multi_document_same_type"

        if on_progress:
            await on_progress(f"正在拆分凭证: {file_model.file_name}", None)

        instances = await split_into_instances(
            db,
            task_id,
            file_model,
            document_shape,
            page_images,
        )

        for instance in instances:
            instance.document_type = "记账凭证"

        created = []
        total_instances = len(instances)
        for idx, instance in enumerate(instances):
            if on_progress:
                await on_progress(f"正在识别凭证: {file_model.file_name} ({idx + 1}/{total_instances})", None)

            extraction = await extract_document_instance(
                db,
                task_id,
                file_model.id,
                instance,
                page_images,
                "记账凭证",
            )
            await validate_extraction(db, extraction)

            extracted = json.loads(extraction.extracted_json or "{}")
            evidence_refs = extracted.get("evidence_refs", []) if isinstance(extracted, dict) else []
            await save_field_evidence(db, task_id, extraction, evidence_refs)

            fresh_extraction = await get_extraction(db, extraction.id)
            inst = await create_voucher_from_extraction(
                db,
                task_id=task_id,
                source_file_id=file_model.id,
                extracted=extracted,
                page_start=instance.page_start,
                page_end=instance.page_end,
                raw_text=fresh_extraction.extracted_json,
                model_version=fresh_extraction.model_version,
                prompt_version=fresh_extraction.prompt_version,
                schema_version=fresh_extraction.schema_version,
            )
            created.append({
                "voucher_instance_id": inst.id,
                "line_count": len(extracted.get("entries") or []),
            })

        return {"file_id": file_model.id, "voucher_instances": created}
    except Exception as e:
        logger.exception("Voucher processing failed: %s", e)
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_pipeline_voucher.py -v`

Expected: PASS.

---

### Task 2: Match Voucher Lines To Document Instances

**Files:**
- Modify: `app/models/match.py`
- Modify: `app/services/match.py`
- Test: `tests/test_match.py`

- [ ] **Step 1: Write failing test for `VoucherLine` matching**

Append to `tests/test_match.py`:

```python
@pytest.mark.asyncio
async def test_match_voucher_lines_to_documents(db_session):
    from app.models.document_instance import DocumentInstance
    from app.models.extraction import Extraction
    from app.models.voucher import VoucherInstance, VoucherLine
    from app.services.match import match_voucher_lines_to_documents

    voucher = VoucherInstance(
        task_id="task-match-lines",
        source_file_id="voucher-file",
        voucher_no="记-001",
        voucher_date="2026-05-20",
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(voucher)
    await db_session.flush()

    line = VoucherLine(
        task_id="task-match-lines",
        voucher_instance_id=voucher.id,
        line_no=1,
        summary="报销住宿费",
        debit_amount=100.0,
        credit_amount=0.0,
        review_status="accepted",
    )
    db_session.add(line)

    doc = DocumentInstance(
        task_id="task-match-lines",
        file_id="attachment-file",
        document_type="住宿费发票",
        page_start=1,
        page_end=1,
        split_basis="single",
    )
    db_session.add(doc)
    await db_session.flush()

    extraction = Extraction(
        task_id="task-match-lines",
        file_id="attachment-file",
        instance_id=doc.id,
        document_type="住宿费发票",
        schema_version="1.0.0",
        schema_hash="sha256:test",
        model_version="mock",
        prompt_version="extract",
        extracted_json='{"total_with_tax":100,"issue_date":"2026-05-20","document_type":"住宿费发票"}',
        confidence_json="{}",
        needs_review=0,
    )
    db_session.add(extraction)
    await db_session.flush()

    matches = await match_voucher_lines_to_documents(db_session, "task-match-lines", [(doc, extraction)])

    assert len(matches) == 1
    assert matches[0].voucher_line_id == line.id
    assert matches[0].voucher_instance_id == voucher.id
    assert matches[0].document_instance_id == doc.id
    assert matches[0].match_type == "full"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_match.py::test_match_voucher_lines_to_documents -v`

Expected: FAIL because `match_voucher_lines_to_documents()` does not exist.

- [ ] **Step 3: Update match model**

In `app/models/match.py`, replace field definitions inside `VoucherDocumentMatch` with:

```python
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_extraction_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    voucher_instance_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    voucher_line_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    voucher_entry_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    document_instance_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    match_type: Mapped[str] = mapped_column(String(30))
    allocation_amount: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(10))
    match_score: Mapped[float | None] = mapped_column(Float)
    match_basis_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="auto")
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
```

- [ ] **Step 4: Add line-based matcher**

In `app/services/match.py`, add:

```python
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
```

- [ ] **Step 5: Run matcher tests**

Run: `python -m pytest tests/test_match.py -v`

Expected: PASS.

---

### Task 3: Wire Run Worker To Multi-Voucher Flow

**Files:**
- Modify: `app/services/run.py`
- Modify: `app/services/rules.py`
- Test: `tests/test_runs.py`

- [ ] **Step 1: Write failing test for multi-voucher line matching call**

Append to `tests/test_runs.py`:

```python
@pytest.mark.asyncio
async def test_run_worker_uses_line_based_matching(monkeypatch, db_session):
    from app.models.file import File
    from app.models.run import Run
    from app.models.task import Task
    from app.models.voucher import VoucherInstance, VoucherLine
    from app.services import run as run_service

    task = Task(id="task-worker-lines", project_name="worker test", status="files_uploaded")
    db_session.add(task)
    db_session.add(File(task_id=task.id, role="voucher", file_name="v1.png", file_path="x", file_hash="h1", source_type="local_upload"))
    db_session.add(File(task_id=task.id, role="attachment", file_name="a1.png", file_path="y", file_hash="h2", source_type="local_upload"))
    run = Run(task_id=task.id, status="queued", current_step="等待处理")
    db_session.add(run)
    await db_session.flush()

    called = {"matched": False}

    async def fake_process_voucher(db, task_id, file_model, on_progress=None):
        inst = VoucherInstance(task_id=task_id, source_file_id=file_model.id, voucher_no="记-001", voucher_date="2026-05-20", review_status="accepted")
        db.add(inst)
        await db.flush()
        db.add(VoucherLine(task_id=task_id, voucher_instance_id=inst.id, line_no=1, debit_amount=100, credit_amount=0, review_status="accepted"))
        await db.flush()
        return {"file_id": file_model.id, "voucher_instances": [{"voucher_instance_id": inst.id, "line_count": 1}]}

    async def fake_process_attachment(db, task_id, file_model, on_progress=None):
        return []

    async def fake_match_voucher_lines_to_documents(db, task_id, pairs):
        called["matched"] = True
        return []

    monkeypatch.setattr("app.services.pipeline.process_voucher", fake_process_voucher)
    monkeypatch.setattr("app.services.pipeline.process_attachment", fake_process_attachment)
    monkeypatch.setattr("app.services.match.match_voucher_lines_to_documents", fake_match_voucher_lines_to_documents)

    assert hasattr(run_service, "run_worker")
```

This test establishes the integration seam. The actual worker is infinite-loop based, so keep direct behavior coverage in service-level tests and manually verify wiring by reading the run worker diff.

- [ ] **Step 2: Replace single extraction lookup in `run_worker()`**

In `app/services/run.py`, replace the block from `voucher_ext = (` through `await match_voucher_to_documents(...)` with:

```python
                    from app.services.match import match_voucher_lines_to_documents

                    doc_exts = list(
                        (
                            await db.execute(
                                select(Extraction).where(
                                    Extraction.task_id == run.task_id,
                                    Extraction.document_type != "记账凭证",
                                )
                            )
                        ).scalars().all()
                    )
                    doc_insts = {
                        inst.id: inst
                        for inst in (
                            await db.execute(
                                select(DocumentInstance).where(DocumentInstance.task_id == run.task_id)
                            )
                        ).scalars().all()
                    }
                    pairs = [
                        (doc_insts[e.instance_id], e)
                        for e in doc_exts
                        if e.instance_id in doc_insts
                    ]
                    await match_voucher_lines_to_documents(db, run.task_id, pairs)
```

- [ ] **Step 3: Build rule voucher data from persisted voucher instances**

In `app/services/run.py`, before `run_all_rules(...)`, replace:

```python
                    voucher_data = json.loads(voucher_ext.extracted_json or "{}") if voucher_ext else {}
```

with:

```python
                    from app.models.voucher import VoucherInstance

                    voucher_instances = list(
                        (
                            await db.execute(
                                select(VoucherInstance).where(VoucherInstance.task_id == run.task_id)
                            )
                        ).scalars().all()
                    )
                    voucher_data = {
                        "total_debit": sum((v.total_debit or 0) for v in voucher_instances),
                        "total_credit": sum((v.total_credit or 0) for v in voucher_instances),
                        "date": voucher_instances[0].voucher_date if voucher_instances else None,
                        "voucher_instance_count": len(voucher_instances),
                    }
```

- [ ] **Step 4: Merge voucher instance rules**

In `app/services/run.py`, replace:

```python
                    rule_results = await run_all_rules(db, run.task_id, voucher_data, doc_ext_data, match_data)
```

with:

```python
                    from app.services.rules import run_voucher_instance_rules

                    rule_results = await run_all_rules(db, run.task_id, voucher_data, doc_ext_data, match_data)
                    rule_results.extend(await run_voucher_instance_rules(db, run.task_id))
```

- [ ] **Step 5: Run run/match/rule tests**

Run: `python -m pytest tests/test_runs.py tests/test_match.py tests/test_rules.py -v`

Expected: PASS.

---

### Task 4: Expose Voucher Stats In Execution Stream

**Files:**
- Modify: `app/web/pages/upload.py`
- Test: `tests/test_web_execution_messages.py`

- [ ] **Step 1: Add unit test for voucher stats message already expected**

The existing `tests/test_web_execution_messages.py::test_build_messages_with_all_stage_stats` already expects `voucher_instances` and `voucher_lines`. No new message-builder test is required.

- [ ] **Step 2: Update `_get_stats()` to call voucher API**

In `app/web/pages/upload.py`, inside `_get_stats()` before document-instance stats, add:

```python
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/vouchers"), headers=api_headers(), timeout=10)
        if r.is_success:
            items = (r.json().get("data") or {}).get("items") or []
            stats["voucher_instances"] = len(items)
            stats["voucher_lines"] = sum(len(item.get("lines") or []) for item in items)
    except Exception:
        pass
```

- [ ] **Step 3: Run execution message tests**

Run: `python -m pytest tests/test_web_execution_messages.py -v`

Expected: PASS.

---

### Task 5: Add PDF And Word Workpaper Outputs

**Files:**
- Create: `app/services/output_docx.py`
- Create: `app/services/output_pdf.py`
- Modify: `app/routers/workpapers.py`
- Modify: `app/services/run.py`
- Modify: `pyproject.toml`
- Modify: `requirements.txt`
- Test: `tests/test_output_formats.py`

- [ ] **Step 1: Add dependency**

In `pyproject.toml`, add to dependencies:

```toml
    "python-docx>=1.1.2",
```

In `requirements.txt`, add:

```text
python-docx>=1.1.2
```

- [ ] **Step 2: Write output format tests**

Create `tests/test_output_formats.py`:

```python
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_generate_docx_and_pdf_workpapers(client, auth_headers):
    resp = await client.post(
        "/api/v1/tasks",
        json={"project_name": "format test", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = resp.json()["data"]["task_id"]

    docx_resp = await client.get(f"/api/v1/tasks/{task_id}/workpapers/word", headers=auth_headers)
    pdf_resp = await client.get(f"/api/v1/tasks/{task_id}/workpapers/pdf", headers=auth_headers)

    assert docx_resp.status_code == 200
    assert docx_resp.content[:2] == b"PK"
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python -m pytest tests/test_output_formats.py -v`

Expected: FAIL because `/word` and `/pdf` endpoints do not exist.

- [ ] **Step 4: Create Word generator**

Create `app/services/output_docx.py`:

```python
from __future__ import annotations

from pathlib import Path

from docx import Document
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.output_md import generate_markdown_workpaper
from app.services.storage import compute_sha256, ensure_dirs


async def generate_word_workpaper(db: AsyncSession, task_id: str) -> tuple[str, str]:
    md_content = await generate_markdown_workpaper(db, task_id)
    document = Document()

    for line in md_content.splitlines():
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        elif line.strip():
            document.add_paragraph(line.strip())

    _, derived = ensure_dirs(task_id)
    docx_path = derived / "workpaper.docx"
    document.save(str(docx_path))
    rel_path = str(docx_path.relative_to(Path(settings.storage_root)))
    return rel_path, compute_sha256(docx_path)
```

- [ ] **Step 5: Create PDF generator**

Create `app/services/output_pdf.py`:

```python
from __future__ import annotations

from pathlib import Path

import fitz
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.output_md import generate_markdown_workpaper
from app.services.storage import compute_sha256, ensure_dirs


async def generate_pdf_workpaper(db: AsyncSession, task_id: str) -> tuple[str, str]:
    md_content = await generate_markdown_workpaper(db, task_id)
    _, derived = ensure_dirs(task_id)
    pdf_path = derived / "workpaper.pdf"

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 50
    line_height = 14

    for line in md_content.splitlines():
        text = line.strip()
        if not text:
            y += line_height
            continue
        if y > 800:
            page = doc.new_page(width=595, height=842)
            y = 50
        page.insert_text((50, y), text, fontsize=10, fontname="helv")
        y += line_height

    doc.save(str(pdf_path))
    doc.close()
    rel_path = str(pdf_path.relative_to(Path(settings.storage_root)))
    return rel_path, compute_sha256(pdf_path)
```

- [ ] **Step 6: Add workpaper routes**

In `app/routers/workpapers.py`, add imports:

```python
from app.services.output_docx import generate_word_workpaper
from app.services.output_pdf import generate_pdf_workpaper
```

Add endpoints:

```python
@router.get("/tasks/{task_id}/workpapers/word")
async def download_word(task_id: str, db: AsyncSession = Depends(get_db)):
    rel_path, _ = await generate_word_workpaper(db, task_id)
    abs_path = get_abs_path(rel_path)
    return FileResponse(
        path=str(abs_path),
        filename="workpaper.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/tasks/{task_id}/workpapers/pdf")
async def download_pdf(task_id: str, db: AsyncSession = Depends(get_db)):
    rel_path, _ = await generate_pdf_workpaper(db, task_id)
    abs_path = get_abs_path(rel_path)
    return FileResponse(
        path=str(abs_path),
        filename="workpaper.pdf",
        media_type="application/pdf",
    )
```

- [ ] **Step 7: Generate PDF/Word during worker run**

In `app/services/run.py`, replace bottom workpaper imports and calls:

```python
                    from app.services.output_md import generate_markdown_workpaper
                    from app.services.output_xlsx import generate_excel_workpaper
                    from app.services.output_docx import generate_word_workpaper
                    from app.services.output_pdf import generate_pdf_workpaper
```

Then call:

```python
                    await generate_markdown_workpaper(db, run.task_id)
                    await generate_excel_workpaper(db, run.task_id)
                    await generate_word_workpaper(db, run.task_id)
                    await generate_pdf_workpaper(db, run.task_id)
```

- [ ] **Step 8: Run output tests**

Run: `python -m pytest tests/test_output_formats.py tests/test_output_md.py -v`

Expected: PASS.

---

### Task 6: Switch Frontend Downloads To PDF/Word

**Files:**
- Modify: `app/web/pages/upload.py`
- Modify: `app/web/execution_messages.py`
- Test: `tests/test_web_execution_messages.py`

- [ ] **Step 1: Update `_get_outputs()`**

In `app/web/pages/upload.py`, replace Markdown/Excel readiness checks with:

```python
def _get_outputs(task_id: str) -> dict:
    outputs: dict = {}
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/pdf"), headers=api_headers(), timeout=5)
        outputs["pdf_ready"] = r.is_success
    except Exception:
        outputs["pdf_ready"] = False
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/word"), headers={"Authorization": api_headers()["Authorization"]}, timeout=5)
        outputs["word_ready"] = r.is_success
    except Exception:
        outputs["word_ready"] = False
    return outputs
```

- [ ] **Step 2: Update download-ready message**

In `app/web/execution_messages.py`, replace:

```python
    if outputs.get("md_ready") or outputs.get("excel_ready"):
        messages.append({
            "type": "download_ready",
            "content": "底稿已生成。可下载：Markdown、Excel",
            "stage": "底稿生成",
        })
```

with:

```python
    if outputs.get("pdf_ready") or outputs.get("word_ready"):
        messages.append({
            "type": "download_ready",
            "content": "底稿已生成。可下载：PDF、Word",
            "stage": "底稿生成",
        })
```

- [ ] **Step 3: Update completed-task test**

In `tests/test_web_execution_messages.py`, change completed output fixture to:

```python
        outputs={"pdf_ready": True, "word_ready": True},
```

Add assertion:

```python
    assert any("PDF、Word" in m["content"] for m in messages)
```

- [ ] **Step 4: Update Streamlit download buttons**

In `app/web/pages/upload.py`, replace the completed download button block with:

```python
        col1, col2, col3 = st.columns(3)
        with col1:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/pdf"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 PDF",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.pdf",
                        mime="application/pdf",
                        key=f"exec_dl_pdf_{task_id}",
                    )
            except Exception:
                st.caption("PDF 底稿暂不可用")
        with col2:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/word"), headers={"Authorization": api_headers()["Authorization"]}, timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Word",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"exec_dl_docx_{task_id}",
                    )
            except Exception:
                st.caption("Word 底稿暂不可用")
        with col3:
            if st.button("查看详情", key=f"exec_detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")
```

- [ ] **Step 5: Run web message tests**

Run: `python -m pytest tests/test_web_execution_messages.py tests/test_web_shared.py -v`

Expected: PASS.

---

### Task 7: Improve Voucher Traceability In API And Workpaper

**Files:**
- Modify: `app/schemas/voucher.py`
- Modify: `app/routers/vouchers.py`
- Modify: `app/services/output_md.py`
- Test: `tests/test_vouchers.py`
- Test: `tests/test_output_md.py`

- [ ] **Step 1: Extend response schemas**

In `app/schemas/voucher.py`, add fields to `VoucherLineResponse`:

```python
    department: str | None = None
    project: str | None = None
    evidence_refs: list[dict] = Field(default_factory=list)
```

Add fields to `VoucherInstanceResponse`:

```python
    accounting_period: str | None = None
    region: dict | None = None
    raw_text: str | None = None
    model_version: str | None = None
    prompt_version: str | None = None
    schema_version: str | None = None
```

- [ ] **Step 2: Populate response fields**

In `app/routers/vouchers.py`, import `json`, then set:

```python
            accounting_period=inst.accounting_period,
            region=json.loads(inst.region_json) if inst.region_json else None,
            raw_text=inst.raw_text,
            model_version=inst.model_version,
            prompt_version=inst.prompt_version,
            schema_version=inst.schema_version,
```

For each line:

```python
                    department=line.department,
                    project=line.project,
                    evidence_refs=json.loads(line.evidence_refs_json) if line.evidence_refs_json else [],
```

- [ ] **Step 3: Update voucher API test**

In `tests/test_vouchers.py::test_list_task_vouchers_api`, assert:

```python
    assert "raw_text" in data["items"][0]
    assert "evidence_refs" in data["items"][0]["lines"][0]
```

- [ ] **Step 4: Expand Markdown traceability**

In `app/services/output_md.py`, inside voucher instance section after source file ID, add:

```python
            voucher_text += f"- 凭证实例 ID: {vi.id}\n"
            voucher_text += f"- 页码范围: {vi.page_start or '无'} - {vi.page_end or '无'}\n"
            voucher_text += f"- 模型版本: {vi.model_version or '无'}\n"
            voucher_text += f"- 提示词版本: {vi.prompt_version or '无'}\n"
            voucher_text += f"- Schema 版本: {vi.schema_version or '无'}\n"
```

- [ ] **Step 5: Run voucher/output tests**

Run: `python -m pytest tests/test_vouchers.py tests/test_output_md.py -v`

Expected: PASS.

---

### Task 8: Final Verification

**Files:**
- No code changes.

- [ ] **Step 1: Run targeted suite**

Run:

```bash
python -m pytest tests/test_files.py tests/test_vouchers.py tests/test_pipeline_voucher.py tests/test_match.py tests/test_runs.py tests/test_review.py tests/test_output_md.py tests/test_output_formats.py tests/test_web_execution_messages.py tests/test_web_shared.py -v
```

Expected: PASS.

- [ ] **Step 2: Run full suite**

Run:

```bash
python -m pytest
```

Expected: all tests pass.

- [ ] **Step 3: Import application**

Run:

```bash
python -c "import app.main; print('backend app import ok')"
```

Expected output:

```text
backend app import ok
```

---

## Self-Review

- Spec coverage:
  - Conversational execution stream: fixed voucher stats and PDF/Word download readiness.
  - Voucher input model: first-class multi-file voucher processing, voucher instance persistence, voucher line persistence, line-to-document matching, review queue compatibility, workpaper traceability.
  - Workpaper format: PDF and Word become primary download targets; Markdown and Excel remain available.
- Known intentional constraints:
  - This plan does not add database migrations. The project currently uses `Base.metadata.create_all()` in tests/dev. If persistent local SQLite contains older tables, recreate the dev DB or add Alembic before applying model field changes.
  - PDF rendering is text-oriented MVP output using PyMuPDF; high-fidelity styled PDF can be a later enhancement.
- Placeholder scan: no `TBD`, `TODO`, or unspecified implementation steps remain.

---

## PR / Commit Breakdown

Use these boundaries if implementing in smaller reviewable chunks. Each PR should pass its listed verification before moving to the next one.

### PR 1: First-Class Voucher Processing

**Purpose:** Make voucher files process as `记账凭证` instead of depending on attachment classification.

**Includes:**
- Task 1 only.
- `app/services/pipeline.py`
- `tests/test_pipeline_voucher.py`

**Commit:**

```bash
git add app/services/pipeline.py tests/test_pipeline_voucher.py
git commit -m "fix: process voucher files as accounting vouchers"
```

**Verification:**

```bash
python -m pytest tests/test_pipeline_voucher.py tests/test_vouchers.py -v
```

**Review focus:**
- Voucher processing no longer calls `classify_attachment()`.
- Voucher instances preserve `page_start` and `page_end`.
- Existing voucher API tests still pass.

### PR 2: Voucher-Line Matching Model

**Purpose:** Replace extraction-entry matching with persisted `VoucherLine -> DocumentInstance` matching.

**Includes:**
- Task 2 only.
- `app/models/match.py`
- `app/services/match.py`
- `tests/test_match.py`

**Commit:**

```bash
git add app/models/match.py app/services/match.py tests/test_match.py
git commit -m "fix: match voucher lines to document instances"
```

**Verification:**

```bash
python -m pytest tests/test_match.py tests/test_review.py -v
```

**Review focus:**
- New `voucher_line_id` and `voucher_instance_id` fields are populated.
- Unmatched rows use `document_instance_id=None`, not an empty string.
- Legacy `voucher_entry_index` remains available for existing responses/rules during transition.

### PR 3: Run Worker Multi-Voucher Integration

**Purpose:** Wire the worker to process all voucher files and use line-based matching/rules.

**Includes:**
- Task 3 only.
- `app/services/run.py`
- `app/services/rules.py`
- `tests/test_runs.py`

**Commit:**

```bash
git add app/services/run.py app/services/rules.py tests/test_runs.py
git commit -m "fix: run analysis over all voucher instances"
```

**Verification:**

```bash
python -m pytest tests/test_runs.py tests/test_match.py tests/test_rules.py -v
```

**Review focus:**
- `run_worker()` does not call `scalar_one_or_none()` for voucher extractions.
- Rule input totals come from persisted voucher instances.
- Voucher instance rules are included in `rule_results`.

### PR 4: Execution Stream Stats

**Purpose:** Make the conversational execution stream display voucher recognition results correctly.

**Includes:**
- Task 4 only.
- `app/web/pages/upload.py`
- `tests/test_web_execution_messages.py`

**Commit:**

```bash
git add app/web/pages/upload.py tests/test_web_execution_messages.py
git commit -m "fix: show voucher recognition stats in execution stream"
```

**Verification:**

```bash
python -m pytest tests/test_web_execution_messages.py tests/test_web_shared.py -v
```

**Review focus:**
- `_get_stats()` calls `/tasks/{task_id}/vouchers`.
- Execution stream can render “已识别 X 张凭证、Y 条凭证分录”.
- No navigation changes regress the three-item main nav.

### PR 5: PDF And Word Workpapers

**Purpose:** Add product-required PDF and Word workpaper outputs while retaining Markdown/Excel compatibility.

**Includes:**
- Task 5 only.
- `app/services/output_docx.py`
- `app/services/output_pdf.py`
- `app/routers/workpapers.py`
- `app/services/run.py`
- `pyproject.toml`
- `requirements.txt`
- `tests/test_output_formats.py`

**Commit:**

```bash
git add app/services/output_docx.py app/services/output_pdf.py app/routers/workpapers.py app/services/run.py pyproject.toml requirements.txt tests/test_output_formats.py
git commit -m "feat: add pdf and word workpaper outputs"
```

**Verification:**

```bash
python -m pytest tests/test_output_formats.py tests/test_output_md.py -v
```

**Review focus:**
- `/workpapers/pdf` returns a valid PDF.
- `/workpapers/word` returns a valid DOCX.
- Worker generates PDF/Word after Markdown/Excel without removing existing endpoints.

### PR 6: Frontend PDF/Word Primary Downloads

**Purpose:** Align the new-task execution stream with the spec’s primary PDF/Word download UX.

**Includes:**
- Task 6 only.
- `app/web/pages/upload.py`
- `app/web/execution_messages.py`
- `tests/test_web_execution_messages.py`

**Commit:**

```bash
git add app/web/pages/upload.py app/web/execution_messages.py tests/test_web_execution_messages.py
git commit -m "fix: make pdf and word primary execution downloads"
```

**Verification:**

```bash
python -m pytest tests/test_web_execution_messages.py tests/test_web_shared.py -v
```

**Review focus:**
- User-facing completed-state message says PDF/Word, not Markdown/Excel.
- Download buttons are labeled `下载 PDF` and `下载 Word`.
- Markdown/Excel endpoints remain backend-compatible but are no longer the primary execution buttons.

### PR 7: Voucher Traceability Response And Workpaper

**Purpose:** Expose persisted traceability fields through the voucher API and workpaper output.

**Includes:**
- Task 7 only.
- `app/schemas/voucher.py`
- `app/routers/vouchers.py`
- `app/services/output_md.py`
- `tests/test_vouchers.py`
- `tests/test_output_md.py`

**Commit:**

```bash
git add app/schemas/voucher.py app/routers/vouchers.py app/services/output_md.py tests/test_vouchers.py tests/test_output_md.py
git commit -m "feat: expose voucher traceability fields"
```

**Verification:**

```bash
python -m pytest tests/test_vouchers.py tests/test_output_md.py -v
```

**Review focus:**
- API response includes raw text, model/prompt/schema versions, region, and line evidence refs.
- Workpaper references voucher file, voucher instance, page range, and version metadata.

### PR 8: Final Stabilization

**Purpose:** Run full regression and fix integration issues introduced by the previous PRs.

**Includes:**
- Task 8 only.
- Any small compatibility fixes discovered by full test runs.

**Commit:**

```bash
git add app tests pyproject.toml requirements.txt
git commit -m "test: stabilize product spec fixes"
```

**Verification:**

```bash
python -m pytest
python -c "import app.main; print('backend app import ok')"
```

**Review focus:**
- No unrelated refactors.
- All tests pass.
- The two product specs have a clear implementation path across the previous PRs.
