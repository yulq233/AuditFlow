# AuditFlow 分析与输出 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans.

**Goal:** 实现凭证与单据匹配、确定性规则校验、AI 风险分析、人工复核队列、工作底稿生成（Markdown + Excel）、Webhook 回调。

**Architecture:** 匹配引擎 + 规则引擎以纯函数实现（无 AI 依赖）。AI 风险分析用第二阶段的 Claude 调用（含所有上下文）。工作底稿用 Jinja2 模板生成 Markdown + openpyxl 生成 Excel。Webhook 用 httpx 异步发送 + 重试。

**Tech Stack:** Jinja2, openpyxl, httpx

---

## 文件结构（新增/修改）

```
app/services/
├── match.py            # 凭证行与单据实例多对多匹配
├── rules.py            # 确定性规则引擎
├── risk.py             # AI 风险分析（第二阶段调用）
├── review.py           # 人工复核队列管理
├── output_md.py        # Markdown 工作底稿生成
├── output_xlsx.py      # Excel 工作底稿生成
├── webhook.py          # Webhook 回调 + 重试
app/routers/
├── results.py          # GET /result, /document-instances, /matches, /rule-results, /risk-analysis, /field-evidence
├── reviews.py          # GET /review-items, POST /reviews
├── workpapers.py       # GET /workpapers/{format}
app/main.py             # 修改：挂载新路由
app/services/run.py     # 修改：worker 增加 matching/validating/analyzing/generating 步骤
tests/
├── test_match.py
├── test_rules.py
├── test_review.py
└── test_workpaper.py
```

---

### Task 1: 新增依赖

**Files:**
- Modify: `pyproject.toml` — 添加 `jinja2>=3.1`, `httpx>=0.28.0`
- Modify: `requirements.txt`

- [ ] **Step 1:** 安装

```bash
cd D:/AI/Codex/auditFlow && pip install jinja2 httpx && pip freeze | grep -E "jinja2|httpx"
```

- [ ] **Step 2:** 更新 pyproject.toml dependencies 加 `"jinja2>=3.1"` 和 `"httpx>=0.28.0"`，更新 requirements.txt 同

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add pyproject.toml requirements.txt && git commit -m "feat: add jinja2 and httpx for workpapers and webhooks"
```

---

### Task 2: 匹配引擎

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\match.py`

- [ ] **Step 1: 编写 match.py**

```python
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
```

- [ ] **Step 2: 验证**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.services.match import match_voucher_to_documents; print('Match OK')"
```

- [ ] **Step 3: Commit**

---

### Task 3: 规则引擎

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\rules.py`

- [ ] **Step 1: 编写 rules.py**

```python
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
```

- [ ] **Step 2: 验证** `python -c "from app.services.rules import run_all_rules; print('Rules OK')"`

- [ ] **Step 3: Commit**

---

### Task 4: AI 风险分析服务

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\risk.py`

```python
from __future__ import annotations

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import get_client
from app.models.analysis import Analysis

logger = logging.getLogger("auditflow.risk")

RISK_SYSTEM = """你是审计抽凭助手。请基于记账凭证JSON、附件结构化JSON和规则校验结果，识别审计风险。

重点关注：
1. 金额是否一致
2. 附件是否支持凭证摘要和科目
3. 日期是否异常
4. 交易对手、发票抬头、银行账户是否异常
5. 是否存在缺失附件、重复附件、票据类型不匹配
6. 是否存在一个单据实例重复支持多张凭证
7. 是否存在低置信度关键字段支撑了重要结论

输出JSON：{"overall_risk_level": "低/中/高", "risk_findings": [], "conclusion": ""}"""

RISK_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_risk_level": {"type": "string", "enum": ["低", "中", "高"]},
        "risk_findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "risk_type": {"type": "string"},
                    "risk_level": {"type": "string", "enum": ["低", "中", "高"]},
                    "description": {"type": "string"},
                    "evidence": {"type": "array", "items": {"type": "string"}},
                    "suggested_audit_procedure": {"type": "string"},
                },
                "required": ["risk_type", "risk_level", "description"],
            },
        },
        "conclusion": {"type": "string"},
    },
    "required": ["overall_risk_level", "risk_findings", "conclusion"],
}


async def analyze_risk(
    db: AsyncSession,
    task_id: str,
    voucher_json: dict,
    extractions_json: list[dict],
    rule_results_json: list[dict],
) -> Analysis:
    """AI risk analysis based on all structured data and rule results."""
    client = get_client()

    context = {
        "voucher": voucher_json,
        "attachments": extractions_json,
        "rule_results": rule_results_json,
    }
    user_msg = f"请分析以下抽凭样本的审计风险：\n{json.dumps(context, ensure_ascii=False, indent=2)}"

    response = await client.generate(
        system_prompt=RISK_SYSTEM,
        user_message=user_msg,
        json_schema=RISK_SCHEMA,
    )

    risk_data = response.structured_output or {
        "overall_risk_level": "中",
        "risk_findings": [],
        "conclusion": "AI分析未返回有效结果",
    }

    analysis = Analysis(
        task_id=task_id,
        rule_results_json=json.dumps(rule_results_json, ensure_ascii=False),
        ai_risk_json=json.dumps(risk_data, ensure_ascii=False),
    )
    db.add(analysis)
    await db.flush()
    return analysis
```

- [ ] **Step 2: 验证** `python -c "from app.services.risk import analyze_risk; print('Risk OK')"`

- [ ] **Step 3: Commit**

---

### Task 5: 复核队列管理

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\review.py`

```python
from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.extraction import Extraction
from app.models.evidence import FieldEvidence
from app.models.review import ReviewRecord
from app.models.match import VoucherDocumentMatch

logger = logging.getLogger("auditflow.review")


async def generate_review_queue(
    db: AsyncSession,
    task_id: str,
) -> list[dict]:
    """Generate all items needing human review. Returns summary list."""
    items: list[dict] = []

    # 1. Low-confidence fields
    evidence_q = select(FieldEvidence).where(
        FieldEvidence.task_id == task_id,
        FieldEvidence.confidence < 0.85,
    )
    result = await db.execute(evidence_q)
    for ev in result.scalars():
        items.append({
            "target_type": "field",
            "target_id": ev.id,
            "field_path": ev.field_path,
            "current_value": ev.field_value,
            "confidence": ev.confidence,
            "reason": f"低置信度字段 (confidence={ev.confidence})",
        })

    # 2. Low-confidence extractions
    ext_q = select(Extraction).where(
        Extraction.task_id == task_id,
        Extraction.needs_review == 1,
    )
    result = await db.execute(ext_q)
    for ext in result.scalars():
        items.append({
            "target_type": "extraction",
            "target_id": ext.id,
            "document_type": ext.document_type,
            "reason": "提取结果需要复核",
        })

    # 3. Unmatched entries
    match_q = select(VoucherDocumentMatch).where(
        VoucherDocumentMatch.task_id == task_id,
        VoucherDocumentMatch.match_type == "unmatched",
    )
    result = await db.execute(match_q)
    for m in result.scalars():
        items.append({
            "target_type": "match",
            "target_id": m.id,
            "voucher_entry_index": m.voucher_entry_index,
            "reason": "凭证行未匹配到单据实例",
            "amount": m.allocation_amount,
        })

    return items


async def submit_review(
    db: AsyncSession,
    task_id: str,
    target_type: str,
    target_id: str,
    field_path: str | None,
    old_value: str | None,
    new_value: str,
    review_status: str,
    reviewer: str,
    review_comment: str | None,
) -> ReviewRecord:
    """Submit a human review record."""
    record = ReviewRecord(
        task_id=task_id,
        target_type=target_type,
        target_id=target_id,
        field_path=field_path,
        old_value=old_value,
        new_value=new_value,
        review_status=review_status,
        reviewer=reviewer,
        review_comment=review_comment,
    )
    db.add(record)
    await db.flush()
    return record
```

- [ ] **Step 2: 验证** `python -c "from app.services.review import generate_review_queue; print('Review OK')"`

- [ ] **Step 3: Commit**

---

### Task 6: Markdown 工作底稿生成

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\output_md.py`

```python
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task
from app.models.extraction import Extraction
from app.models.match import VoucherDocumentMatch
from app.models.analysis import Analysis
from app.models.review import ReviewRecord

WORKPAPER_TEMPLATE = """# 抽凭工作底稿

## 一、抽凭基本信息

| 项目 | 内容 |
|------|------|
| 抽凭编号 | {sample_no} |
| 被审计单位 | {entity_name} |
| 期间 | {period} |
| 项目名称 | {project_name} |
| 生成时间 | {generated_at} |

## 二、记账凭证信息

{voucher_section}

## 三、附件识别明细

{attachments_section}

## 四、凭证与单据匹配关系

{match_section}

## 五、自动核对结果

{rules_section}

## 六、AI风险分析

{risk_section}

## 七、人工复核记录

{review_section}

## 八、未解决事项

{unresolved_section}
"""


async def generate_markdown_workpaper(
    db: AsyncSession,
    task_id: str,
) -> str:
    """Generate Markdown workpaper for a task."""
    from datetime import datetime, timezone

    task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one()

    # Voucher data
    voucher_ext = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type == "记账凭证")
    )).scalar_one_or_none()

    voucher_text = ""
    if voucher_ext:
        v = json.loads(voucher_ext.extracted_json or "{}")
        voucher_text = f"```json\n{json.dumps(v, ensure_ascii=False, indent=2)}\n```"

    # Attachments
    att_exts = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type != "记账凭证")
    )).scalars().all()

    att_lines = []
    for ext in att_exts:
        data = json.loads(ext.extracted_json or "{}")
        conf = json.loads(ext.confidence_json or "{}")
        att_lines.append(f"- **{ext.document_type}** (ID: {ext.instance_id})")
        att_lines.append(f"  - 校验状态: {ext.validation_status or 'pending'}")
        att_lines.append(f"  - 置信度: {json.dumps(conf, ensure_ascii=False)}")
        att_lines.append("")

    # Matches
    matches = (await db.execute(
        select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == task_id)
    )).scalars().all()

    match_lines = []
    for m in matches:
        match_lines.append(
            f"| {m.voucher_entry_index} | {m.document_instance_id} | {m.match_type} | "
            f"{m.allocation_amount} | {m.match_score} | {m.status} |"
        )
    match_table = "| 凭证行 | 单据实例 | 匹配类型 | 金额 | 匹配分 | 状态 |\n|---|---|---|---|---|---|\n" + "\n".join(match_lines)

    # Rules + Risk
    analysis = (await db.execute(
        select(Analysis).where(Analysis.task_id == task_id)
    )).scalar_one_or_none()

    rules_text = ""
    risk_text = ""
    if analysis:
        rules = json.loads(analysis.rule_results_json or "[]")
        rules_text = "\n".join(
            f"- [{r['status']}] [{r['severity']}] {r['rule_name']}: {r['finding']}"
            for r in rules
        )
        risk = json.loads(analysis.ai_risk_json or "{}")
        risk_text = f"**风险等级:** {risk.get('overall_risk_level', 'N/A')}\n\n"
        for f in risk.get("risk_findings", []):
            risk_text += f"- [{f['risk_level']}] {f['risk_type']}: {f['description']}\n"

    # Reviews
    reviews = (await db.execute(
        select(ReviewRecord).where(ReviewRecord.task_id == task_id)
    )).scalars().all()

    review_text = "\n".join(
        f"- [{r.review_status}] {r.target_type}/{r.target_id}: "
        f"{r.old_value} → {r.new_value} ({r.reviewer}: {r.review_comment or ''})"
        for r in reviews
    )

    return WORKPAPER_TEMPLATE.format(
        sample_no=task.sample_no or "-",
        entity_name=task.entity_name or "-",
        period=task.period or "-",
        project_name=task.project_name or "-",
        generated_at=datetime.now(timezone.utc).isoformat(),
        voucher_section=voucher_text or "无",
        attachments_section="\n".join(att_lines) or "无",
        match_section=match_table or "无",
        rules_section=rules_text or "无",
        risk_section=risk_text or "无",
        review_section=review_text or "无",
        unresolved_section="无",
    )
```

- [ ] **Step 2: 验证** `python -c "from app.services.output_md import generate_markdown_workpaper; print('MD output OK')"`

- [ ] **Step 3: Commit**

---

### Task 7: Excel 工作底稿生成

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\output_xlsx.py`

```python
from __future__ import annotations

import io
import json
import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.output_md import generate_markdown_workpaper
from app.services.storage import ensure_dirs, compute_sha256

logger = logging.getLogger("auditflow.output_xlsx")


async def generate_excel_workpaper(
    db: AsyncSession,
    task_id: str,
) -> tuple[str, str]:
    """Generate Excel workpaper. Returns (relative_path, sha256)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "抽凭工作底稿"

    # Sheet 1: Basic info + summary from Markdown (structured as rows)
    md_content = await generate_markdown_workpaper(db, task_id)

    header_font = Font(bold=True, size=14)
    ws.cell(row=1, column=1, value="抽凭工作底稿").font = header_font

    # Write sections as rows
    sections = md_content.split("\n## ")
    row = 3
    for section in sections:
        if not section.strip():
            continue
        lines = section.strip().split("\n")
        header = lines[0].strip("# ").strip()
        ws.cell(row=row, column=1, value=header).font = Font(bold=True, size=12)
        row += 1
        for line in lines[1:]:
            ws.cell(row=row, column=1, value=line.strip())
            row += 1
        row += 1

    # Save
    _, derived = ensure_dirs(task_id)
    xlsx_path = derived / "workpaper.xlsx"
    wb.save(str(xlsx_path))

    from app.config import settings
    rel_path = str(xlsx_path.relative_to(Path(settings.storage_root)))
    file_hash = compute_sha256(xlsx_path)

    return rel_path, file_hash
```

- [ ] **Step 2: 验证** `python -c "from app.services.output_xlsx import generate_excel_workpaper; print('XLSX output OK')"`

- [ ] **Step 3: Commit**

---

### Task 8: Webhook 回调

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\services\webhook.py`

```python
from __future__ import annotations

import hashlib
import hmac
import json
import logging

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task

logger = logging.getLogger("auditflow.webhook")


async def send_webhook(
    db: AsyncSession,
    task_id: str,
    event: str,
    status: str,
    run_id: str | None = None,
) -> None:
    """Send webhook callback to task's callback_url."""
    task = (await db.execute(
        __import__("sqlalchemy").select(Task).where(Task.id == task_id)
    )).scalar_one_or_none()

    if not task or not task.callback_url:
        return

    payload = {
        "event": event,
        "task_id": task_id,
        "run_id": run_id,
        "status": status,
        "result_url": f"/api/v1/tasks/{task_id}/result",
        "occurred_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }

    body = json.dumps(payload, ensure_ascii=False)
    # Simple HMAC signature
    from app.config import settings
    signature = hmac.new(
        settings.api_key.encode(), body.encode(), hashlib.sha256
    ).hexdigest()

    max_retries = 3
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    task.callback_url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-AuditFlow-Signature": signature,
                    },
                )
                if resp.status_code < 500:
                    logger.info(f"Webhook sent: {event} -> {task.callback_url}")
                    return
        except Exception as e:
            logger.warning(f"Webhook attempt {attempt+1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                import asyncio
                await asyncio.sleep(2 ** attempt)

    logger.error(f"Webhook failed after {max_retries} attempts: {event}")
```

- [ ] **Step 2: 验证** `python -c "from app.services.webhook import send_webhook; print('Webhook OK')"`

- [ ] **Step 3: Commit**

---

### Task 9: 更新 Run Worker——增加后续步骤

**Files:**
- Modify: `D:\AI\Codex\auditFlow\app\services\run.py`

在 `run_worker()` 中的 attachment 处理循环之后、`completed` 标记之前，增加以下步骤：

```python
                # 5. Matching
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "凭证与单据匹配"
                    run_state.progress = 70
                    from app.services.match import match_voucher_to_documents
                    voucher_ext = (await db.execute(
                        select(Extraction).where(
                            Extraction.task_id == run_state.task_id,
                            Extraction.document_type == "记账凭证",
                        )
                    )).scalar_one_or_none()

                    if voucher_ext:
                        doc_insts = (await db.execute(
                            select(DocumentInstance).where(DocumentInstance.task_id == run_state.task_id)
                        )).scalars().all()
                        doc_exts = (await db.execute(
                            select(Extraction).where(
                                Extraction.task_id == run_state.task_id,
                                Extraction.document_type != "记账凭证",
                            )
                        )).scalars().all()
                        pairs = list(zip(doc_insts, doc_exts))
                        await match_voucher_to_documents(db, run_state.task_id, voucher_ext, pairs)

                # 6. Rule validation
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "规则校验"
                    run_state.progress = 80
                    from app.services.rules import run_all_rules
                    voucher_data = json.loads(voucher_ext.extracted_json or "{}") if voucher_ext else {}
                    doc_ext_data = [
                        json.loads(e.extracted_json or "{}")
                        for e in (doc_exts if doc_exts else [])
                    ]
                    match_data = [
                        {
                            "voucher_entry_index": m.voucher_entry_index,
                            "match_type": m.match_type,
                            "allocation_amount": m.allocation_amount,
                        }
                        for m in (await db.execute(
                            select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == run_state.task_id)
                        )).scalars().all()
                    ]
                    rule_results = await run_all_rules(db, run_state.task_id, voucher_data, doc_ext_data, match_data)

                # 7. AI risk analysis
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "AI风险分析"
                    run_state.progress = 90
                    from app.services.risk import analyze_risk
                    rule_dicts = [
                        {"rule_id": r.rule_id, "rule_name": r.rule_name, "status": r.status, "severity": r.severity, "finding": r.finding}
                        for r in rule_results
                    ]
                    analysis = await analyze_risk(db, run_state.task_id, voucher_data or {}, doc_ext_data, rule_dicts)

                # 8. Review queue
                if not run_state._cancel_event.is_set():
                    from app.services.review import generate_review_queue
                    review_items = await generate_review_queue(db, run_state.task_id)
                    if review_items:
                        await update_task_status(db, run_state.task_id, "needs_review")

                # 9. Workpaper generation
                if not run_state._cancel_event.is_set():
                    run_state.current_step = "底稿生成"
                    run_state.progress = 95
                    from app.services.output_md import generate_markdown_workpaper
                    from app.services.output_xlsx import generate_excel_workpaper
                    from app.services.webhook import send_webhook

                    md_path = await generate_markdown_workpaper(db, run_state.task_id)
                    xlsx_path, xlsx_hash = await generate_excel_workpaper(db, run_state.task_id)
```

需要在此文件顶部添加额外 import：`from sqlalchemy import select` 和 `from app.models.extraction import Extraction` 和 `from app.models.document_instance import DocumentInstance` 和 `from app.models.match import VoucherDocumentMatch`。

- [ ] **Step 2: 验证** `python -c "from app.services.run import run_worker; print('Worker OK')"`

- [ ] **Step 3: Commit**

---

### Task 10: 新增 API 路由——结果查询

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\routers\results.py`
- Modify: `D:\AI\Codex\auditFlow\app\main.py`

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse

router = APIRouter(tags=["results"])


@router.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str, db: AsyncSession = Depends(get_db)):
    """Get full structured result for a task."""
    from app.services.task import get_task
    task = await get_task(db, task_id)
    return ApiResponse.ok({
        "task_id": task.id,
        "status": task.status,
        "message": "Use sub-endpoints for detailed results: /document-instances, /matches, /rule-results, /risk-analysis, /field-evidence",
    })


@router.get("/tasks/{task_id}/document-instances")
async def get_document_instances(
    task_id: str,
    file_id: str | None = None,
    document_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.document_instance import DocumentInstance

    q = select(DocumentInstance).where(DocumentInstance.task_id == task_id)
    if file_id:
        q = q.where(DocumentInstance.file_id == file_id)
    if document_type:
        q = q.where(DocumentInstance.document_type == document_type)

    result = await db.execute(q)
    items = [{"id": i.id, "file_id": i.file_id, "document_type": i.document_type, "page_start": i.page_start, "page_end": i.page_end, "split_basis": i.split_basis} for i in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.get("/tasks/{task_id}/matches")
async def get_matches(task_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from app.models.match import VoucherDocumentMatch

    result = await db.execute(select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == task_id))
    items = [{"id": m.id, "voucher_entry_index": m.voucher_entry_index, "document_instance_id": m.document_instance_id, "match_type": m.match_type, "allocation_amount": m.allocation_amount, "match_score": m.match_score} for m in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.get("/tasks/{task_id}/rule-results")
async def get_rule_results(task_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from app.models.analysis import Analysis
    import json

    result = await db.execute(select(Analysis).where(Analysis.task_id == task_id))
    analysis = result.scalar_one_or_none()
    rules = json.loads(analysis.rule_results_json) if analysis and analysis.rule_results_json else []
    return ApiResponse.ok({"items": rules, "total": len(rules)})


@router.get("/tasks/{task_id}/risk-analysis")
async def get_risk_analysis(task_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from app.models.analysis import Analysis
    import json

    result = await db.execute(select(Analysis).where(Analysis.task_id == task_id))
    analysis = result.scalar_one_or_none()
    risk = json.loads(analysis.ai_risk_json) if analysis and analysis.ai_risk_json else {}
    return ApiResponse.ok(risk)


@router.get("/tasks/{task_id}/field-evidence")
async def get_field_evidence(
    task_id: str,
    file_id: str | None = None,
    instance_id: str | None = None,
    confidence_lt: float | None = None,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.evidence import FieldEvidence

    q = select(FieldEvidence).where(FieldEvidence.task_id == task_id)
    if file_id:
        q = q.where(FieldEvidence.file_id == file_id)
    if instance_id:
        q = q.where(FieldEvidence.instance_id == instance_id)
    if confidence_lt is not None:
        q = q.where(FieldEvidence.confidence < confidence_lt)

    result = await db.execute(q)
    items = [{"id": e.id, "field_path": e.field_path, "field_value": e.field_value, "confidence": e.confidence, "page_no": e.page_no, "source_text": e.source_text} for e in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})
```

在 main.py 中注册：

```python
from app.routers.results import router as result_router
app.include_router(result_router, prefix="/api/v1")
```

---

### Task 11: 复核提交 API

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\routers\reviews.py`
- Modify: `D:\AI\Codex\auditFlow\app\main.py`

- [ ] **Step 1: 编写 routers/reviews.py**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.services.review import generate_review_queue, submit_review

router = APIRouter(tags=["reviews"])


class ReviewSubmitRequest(BaseModel):
    target_type: str
    target_id: str
    field_path: str | None = None
    old_value: str | None = None
    new_value: str
    review_status: str
    reviewer: str
    review_comment: str | None = None


@router.get("/tasks/{task_id}/review-items")
async def get_review_items(task_id: str, db: AsyncSession = Depends(get_db)):
    items = await generate_review_queue(db, task_id)
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.post("/tasks/{task_id}/reviews", status_code=201)
async def submit_task_review(
    task_id: str,
    req: ReviewSubmitRequest,
    db: AsyncSession = Depends(get_db),
):
    record = await submit_review(
        db, task_id, req.target_type, req.target_id,
        req.field_path, req.old_value, req.new_value,
        req.review_status, req.reviewer, req.review_comment,
    )
    return ApiResponse.ok({
        "review_id": record.id,
        "task_id": task_id,
        "review_status": record.review_status,
    })
```

- [ ] **Step 2: 在 main.py 注册**

```python
from app.routers.reviews import router as review_router
app.include_router(review_router, prefix="/api/v1")
```

---

### Task 12: 底稿下载 API

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\routers\workpapers.py`
- Modify: `D:\AI\Codex\auditFlow\app\main.py`

```python
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.output_md import generate_markdown_workpaper
from app.services.output_xlsx import generate_excel_workpaper
from app.services.storage import get_abs_path

router = APIRouter(tags=["workpapers"])


@router.get("/tasks/{task_id}/workpapers/markdown")
async def download_markdown(task_id: str, db: AsyncSession = Depends(get_db)):
    md = await generate_markdown_workpaper(db, task_id)
    return PlainTextResponse(md, media_type="text/markdown")


@router.get("/tasks/{task_id}/workpapers/excel")
async def download_excel(task_id: str, db: AsyncSession = Depends(get_db)):
    rel_path, _ = await generate_excel_workpaper(db, task_id)
    abs_path = get_abs_path(rel_path)
    return FileResponse(
        path=str(abs_path),
        filename="workpaper.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
```

在 main.py 注册：

```python
from app.routers.workpapers import router as workpaper_router
app.include_router(workpaper_router, prefix="/api/v1")
```

---

### Task 13: 测试

**Files:**
- Create: `D:\AI\Codex\auditFlow\tests\test_match.py`
- Create: `D:\AI\Codex\auditFlow\tests\test_rules.py`
- Create: `D:\AI\Codex\auditFlow\tests\test_review.py`

- [ ] **Step 1: test_match.py**

```python
import json
import pytest

from app.services.match import _extract_amount, _extract_date


def test_extract_amount_vat_invoice():
    assert _extract_amount({"total_with_tax": 113.0}, "增值税发票") == 113.0

def test_extract_amount_bank_receipt():
    assert _extract_amount({"amount": 50000.0}, "银行电子回单") == 50000.0

def test_extract_date_vat_invoice():
    assert _extract_date({"issue_date": "2026-05-18"}, "增值税发票") == "2026-05-18"

def test_extract_date_bank_receipt():
    assert _extract_date({"transaction_date": "2026-05-18 10:23:45"}, "银行电子回单") == "2026-05-18"
```

- [ ] **Step 2: test_rules.py**

```python
import pytest
from app.services.rules import run_all_rules


@pytest.mark.asyncio
async def test_balance_pass():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 100.0}, [], [])
    assert results[0].status == "pass"

@pytest.mark.asyncio
async def test_balance_fail():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 99.0}, [], [])
    assert results[0].status == "fail"

@pytest.mark.asyncio
async def test_attachment_count_warn():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 100.0, "attachments_count": 3}, [], [])
    assert results[1].status == "warn"
```

- [ ] **Step 3: test_review.py**

```python
import pytest
from app.services.review import submit_review


@pytest.mark.asyncio
async def test_submit_review(db_session):
    record = await submit_review(
        db_session, "task_x", "field", "target_1",
        "amount", "5000", "50000", "reviewed", "auditor_a", "已核对",
    )
    assert record.review_status == "reviewed"
    assert record.old_value == "5000"
    assert record.new_value == "50000"
```

- [ ] **Step 4: Run all tests** `python -m pytest tests/ -v`

Expected: ~28 tests pass.

---

### Task 14: 最终验证 + Commit

- [ ] Run full test suite: `python -m pytest tests/ -v`
- [ ] Verify imports: `python -c "from app.services import match, rules, risk, review, output_md, output_xlsx, webhook; print('OK')"`
- [ ] Server startup: `timeout 6 python -m uvicorn app.main:app --port 8003`
- [ ] Commit

---

## Plan C 验收标准

- [ ] 匹配引擎按金额/日期/摘要匹配凭证行与单据实例
- [ ] 5 条确定性规则（借贷平衡、附件张数、金额一致性、未匹配行、重复检测）
- [ ] AI 风险分析输出 overall_risk_level + risk_findings + conclusion
- [ ] 复核队列自动生成（低置信度字段、未匹配行、高风险项）
- [ ] Markdown + Excel 工作底稿生成
- [ ] Webhook 回调 + 3 次重试 + HMAC 签名
- [ ] 9 个新 API 端点全部可用
- [ ] 全部测试通过
