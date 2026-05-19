# AuditFlow Streamlit Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建基于 Streamlit 的 Web 前端，支持抽凭任务创建与上传、任务列表看板、处理结果详情、人工复核、工作底稿下载。

**Architecture:** 单页 Streamlit 多页面应用，使用 `st.navigation` 定义 5 个功能页面。通过 httpx 调用后端 REST API（同域或独立部署），API key 存储于 session_state。所有 API 调用经共享 helper 模块统一处理 auth header 和错误。

**Tech Stack:** Streamlit >= 1.36, httpx, Python 3.11+

---

## 文件结构（新增）

```
app/web/
├── __init__.py
├── app.py              # 入口, st.navigation 导航, API client helper
├── pages/
│   ├── __init__.py
│   ├── upload.py        # 新建任务 + 上传凭证/附件 + 启动处理
│   ├── dashboard.py     # 任务列表看板（分页、状态筛选、自动刷新）
│   ├── detail.py        # 任务详情（提取结果/匹配/规则/风险/证据链）
│   ├── review.py        # 人工复核队列 + 提交复核意见
│   └── download.py      # 工作底稿下载（Markdown/Excel 预览+下载）
```

---

### Task 1: 安装 Streamlit 依赖并创建目录骨架

**Files:**
- Modify: `pyproject.toml` — 添加 `"streamlit>=1.36.0"`
- Modify: `requirements.txt`
- Create: `app/web/__init__.py` (空)
- Create: `app/web/pages/__init__.py` (空)

- [ ] **Step 1: 安装 Streamlit**

```bash
cd D:/AI/Codex/auditFlow && python -m pip install streamlit 2>&1 | tail -3
```

- [ ] **Step 2: 更新 pyproject.toml** dependencies 添加 `"streamlit>=1.36.0"`，requirements.txt 添加 `streamlit>=1.36.0`

- [ ] **Step 3: 创建目录骨架**

```bash
mkdir -p D:/AI/Codex/auditFlow/app/web/pages
touch D:/AI/Codex/auditFlow/app/web/__init__.py
touch D:/AI/Codex/auditFlow/app/web/pages/__init__.py
```

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add pyproject.toml requirements.txt app/web/ && git commit -m "feat: add Streamlit dependency and web directory scaffold"
```

---

### Task 2: 编写 app.py（入口 + API client helper + 导航）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\app.py`

```python
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AuditFlow - AI审计抽凭", layout="wide")

# --- init session state ---
if "api_key" not in st.session_state:
    st.session_state.api_key = "sk-auditflow-dev"
if "backend_url" not in st.session_state:
    st.session_state.backend_url = "http://127.0.0.1:8000"

API_PREFIX = "/api/v1"


def api_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {st.session_state.api_key}",
        "Content-Type": "application/json",
    }


def api_url(path: str) -> str:
    return f"{st.session_state.backend_url}{API_PREFIX}{path}"


# --- Sidebar settings ---
with st.sidebar:
    st.title("AuditFlow")
    st.caption("AI 审计抽凭工具")

    st.session_state.backend_url = st.text_input(
        "后端地址", value=st.session_state.backend_url,
    )
    st.session_state.api_key = st.text_input(
        "API Key", value=st.session_state.api_key, type="password",
    )

    st.divider()
    st.caption("v0.1.0 | Plan D")


# --- Navigation ---
pg = st.navigation([
    st.Page("pages/upload.py", title="新建任务", icon="📤"),
    st.Page("pages/dashboard.py", title="任务列表", icon="📋"),
    st.Page("pages/detail.py", title="任务详情", icon="🔍"),
    st.Page("pages/review.py", title="人工复核", icon="✅"),
    st.Page("pages/download.py", title="底稿下载", icon="📥"),
])
pg.run()
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "import streamlit; print('Streamlit', streamlit.__version__); from app.web.app import api_url; print('app OK')"
```

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/web/app.py && git commit -m "feat: add Streamlit app entry point with navigation"
```

---

### Task 3: 新建任务上传页（upload.py）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\pages\upload.py`

```python
from __future__ import annotations

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("新建抽凭任务")


def _create_task(data: dict) -> dict | None:
    try:
        r = httpx.post(api_url("/tasks"), json=data, headers=api_headers(), timeout=30)
        if r.is_success:
            return r.json().get("data")
        st.error(f"创建任务失败: {r.status_code} {r.text[:200]}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


def _upload_files(task_id: str, voucher, attachments) -> bool:
    try:
        files = {}
        if voucher:
            files["voucher"] = (voucher.name, voucher.getvalue(), voucher.type or "application/octet-stream")
        for a in attachments:
            files.setdefault("attachments", []).append(
                ("attachments", (a.name, a.getvalue(), a.type or "application/octet-stream"))
            )
        # Flatten: httpx can handle list of tuples for multi-file upload
        all_files: list = []
        if "voucher" in files:
            all_files.append(("voucher", files["voucher"]))
        if "attachments" in files:
            all_files.extend(files["attachments"])

        r = httpx.post(
            api_url(f"/tasks/{task_id}/files"),
            files=all_files,
            headers={"Authorization": api_headers()["Authorization"]},
            timeout=120,
        )
        if r.is_success:
            return True
        st.error(f"上传文件失败: {r.status_code} {r.text[:200]}")
    except Exception as e:
        st.error(f"上传失败: {e}")
    return False


def _start_run(task_id: str) -> dict | None:
    try:
        r = httpx.post(
            api_url(f"/tasks/{task_id}/runs"),
            json={"run_mode": "full"},
            headers=api_headers(),
            timeout=10,
        )
        if r.is_success:
            return r.json().get("data")
        st.error(f"启动处理失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


# --- Form ---
with st.form("new_task_form"):
    st.subheader("基本信息")
    col1, col2 = st.columns(2)
    with col1:
        project_name = st.text_input("项目名称", placeholder="例如: 2025年度审计")
        entity_name = st.text_input("被审计单位", placeholder="例如: XX有限公司")
    with col2:
        period = st.text_input("期间", placeholder="例如: 2025-01")
        sample_no = st.text_input("抽凭编号", placeholder="例如: SP-2025-001")

    st.subheader("文件上传")
    voucher_file = st.file_uploader("记账凭证", type=["pdf", "png", "jpg", "jpeg", "xlsx", "xls", "csv"], key="voucher")
    attachment_files = st.file_uploader(
        "附件（可多选）", type=["pdf", "png", "jpg", "jpeg", "xlsx", "xls", "csv"],
        accept_multiple_files=True, key="attachments",
    )

    submitted = st.form_submit_button("创建并处理", type="primary")

if submitted:
    if not project_name or not entity_name:
        st.error("请至少填写项目名称和被审计单位")
    else:
        # Step 1: Create task
        with st.spinner("创建任务..."):
            task_data = _create_task({
                "project_name": project_name,
                "entity_name": entity_name,
                "period": period,
                "sample_no": sample_no,
            })
        if not task_data:
            st.stop()

        task_id = task_data["task_id"]
        st.success(f"任务已创建: {task_id}")

        # Step 2: Upload files
        if voucher_file or attachment_files:
            with st.spinner("上传文件..."):
                ok = _upload_files(task_id, voucher_file, attachment_files)
            if not ok:
                st.warning("文件上传失败，可稍后重新上传")
                st.stop()
            st.success("文件上传完成")

        # Step 3: Start run
        with st.spinner("启动 AI 识别处理..."):
            run_data = _start_run(task_id)
        if run_data:
            st.success(f"处理已启动 (Run: {run_data['run_id']})")
            st.info("前往「任务列表」页面查看进度")
        else:
            st.warning("处理启动失败，请前往任务列表手动启动")
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.web.pages.upload import _create_task; print('upload OK')"
```

- [ ] **Step 3: Commit**

---

### Task 4: 任务列表看板（dashboard.py）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\pages\dashboard.py`

```python
from __future__ import annotations

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("任务列表")

STATUS_MAP = {
    "created": ("📝", "已创建"),
    "uploaded": ("📤", "已上传"),
    "processing": ("⏳", "处理中"),
    "preprocessing": ("🔄", "预处理中"),
    "completed": ("✅", "已完成"),
    "needs_review": ("🔍", "待复核"),
    "failed": ("❌", "失败"),
    "cancelled": ("🚫", "已取消"),
}

# --- Fetch tasks ---
def _fetch_tasks(page: int, page_size: int):
    try:
        r = httpx.get(api_url(f"/tasks?page={page}&page_size={page_size}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data", {})
        st.error(f"获取任务列表失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None

# --- Fetch run status for a task ---
def _fetch_latest_run(task_id: str) -> dict | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/runs"), headers=api_headers(), timeout=10)
        if r.is_success:
            runs = r.json().get("data", {}).get("items", [])
            return runs[0] if runs else None
    except Exception:
        pass
    return None

# --- Controls ---
col1, col2 = st.columns([3, 1])
with col1:
    status_filter = st.multiselect(
        "状态筛选", list(STATUS_MAP.keys()),
        format_func=lambda x: STATUS_MAP[x][1],
        default=["created", "uploaded", "processing", "preprocessing"],
    )
with col2:
    page_size = st.selectbox("每页条数", [10, 20, 50], index=1)
    auto_refresh = st.checkbox("自动刷新", False)

if auto_refresh:
    st.rerun = st.empty()  # placeholder; use time.sleep + rerun pattern

# --- Data ---
data = _fetch_tasks(1, page_size)
if not data:
    st.stop()

items = data.get("items", [])
total = data.get("total", 0)

st.caption(f"共 {total} 个任务")

# --- Table ---
for task in items:
    task_id = task["id"]
    status = task.get("status", "created")
    emoji, label = STATUS_MAP.get(status, ("❓", status))

    with st.container():
        cols = st.columns([1, 3, 2, 1, 1])
        with cols[0]:
            st.write(f"{emoji} {label}")
        with cols[1]:
            st.markdown(f"**{task.get('project_name', '-')}** / {task.get('entity_name', '-')}")
        with cols[2]:
            st.caption(f"编号: {task.get('sample_no', '-')} | 期间: {task.get('period', '-')}")
        with cols[3]:
            st.caption(task.get("created_at", "")[:16] if task.get("created_at") else "")
        with cols[4]:
            if st.button("查看详情", key=f"detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")
    st.divider()
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.web.pages.dashboard import _fetch_tasks; print('dashboard OK')"
```

- [ ] **Step 3: Commit**

---

### Task 5: 任务详情页（detail.py）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\pages\detail.py`

```python
from __future__ import annotations

import json

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("任务详情")

# --- Task selector ---
task_id = st.text_input("任务 ID", value=st.session_state.get("selected_task", ""), placeholder="输入任务 ID")
if not task_id:
    st.info("输入任务 ID 或从任务列表页面跳转")
    st.stop()


def _fetch(endpoint: str) -> dict | list | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}{endpoint}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
        st.error(f"请求 {endpoint} 失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


# --- Tabs ---
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "基本信息", "单据实例", "匹配关系", "规则校验", "风险分析",
])

with tab1:
    result = _fetch("/result")
    if result:
        st.json(result)

with tab2:
    di_data = _fetch("/document-instances")
    if di_data:
        items = di_data.get("items", [])
        st.write(f"共 {len(items)} 个单据实例")
        if items:
            st.dataframe(items, use_container_width=True)

with tab3:
    match_data = _fetch("/matches")
    if match_data:
        items = match_data.get("items", [])
        st.write(f"共 {len(items)} 条匹配记录")
        if items:
            st.dataframe(items, use_container_width=True)

with tab4:
    rules_data = _fetch("/rule-results")
    if rules_data:
        items = rules_data.get("items", [])
        st.write(f"共 {len(items)} 条规则结果")
        for r in items:
            emoji = "✅" if r.get("status") == "pass" else ("⚠️" if r.get("status") == "warn" else "❌")
            with st.expander(f"{emoji} [{r.get('severity', 'N/A')}] {r.get('rule_name', 'N/A')}"):
                st.write(r.get("finding", ""))

with tab5:
    risk_data = _fetch("/risk-analysis")
    if risk_data:
        risk_level = risk_data.get("overall_risk_level", "N/A")
        level_color = "red" if risk_level == "高" else ("orange" if risk_level == "中" else "green")
        st.markdown(f"### 整体风险等级: :{level_color}[{risk_level}]")
        st.write(risk_data.get("conclusion", ""))
        st.subheader("风险发现")
        for f in risk_data.get("risk_findings", []):
            with st.expander(f"[{f.get('risk_level', 'N/A')}] {f.get('risk_type', 'N/A')}"):
                st.write("**描述:**", f.get("description", ""))
                st.write("**证据:**", f.get("evidence", []))
                st.write("**建议程序:**", f.get("suggested_audit_procedure", ""))

# --- Evidence ---
st.divider()
st.subheader("字段级证据链")
if st.button("加载证据链"):
    evidence = _fetch("/field-evidence?confidence_lt=1.0")
    if evidence:
        items = evidence.get("items", [])
        st.write(f"共 {len(items)} 条证据")
        if items:
            st.dataframe(items, use_container_width=True)
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.web.pages.detail import _fetch; print('detail OK')"
```

- [ ] **Step 3: Commit**

---

### Task 6: 人工复核页（review.py）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\pages\review.py`

```python
from __future__ import annotations

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("人工复核")

task_id = st.text_input("任务 ID", placeholder="输入需要复核的任务 ID")

if not task_id:
    st.info("输入任务 ID 查看复核队列")
    st.stop()


def _fetch_review_items() -> list:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/review-items"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data", {}).get("items", [])
        st.error(f"获取复核列表失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return []


def _submit_review(target_type: str, target_id: str, field_path: str | None,
                   old_value: str | None, new_value: str, review_status: str,
                   reviewer: str, comment: str | None) -> bool:
    try:
        r = httpx.post(
            api_url(f"/tasks/{task_id}/reviews"),
            json={
                "target_type": target_type,
                "target_id": target_id,
                "field_path": field_path,
                "old_value": old_value,
                "new_value": new_value,
                "review_status": review_status,
                "reviewer": reviewer,
                "review_comment": comment,
            },
            headers=api_headers(),
            timeout=10,
        )
        return r.is_success
    except Exception as e:
        st.error(f"提交失败: {e}")
    return False


# --- Load items ---
if st.button("加载复核队列"):
    st.session_state.review_items = _fetch_review_items()

items = st.session_state.get("review_items", [])
if not items:
    st.info("无待复核项（点击「加载复核队列」刷新）")
    st.stop()

st.write(f"共 {len(items)} 项待复核")

reviewer_name = st.text_input("复核人", value="审计员")

for idx, item in enumerate(items):
    target_type = item.get("target_type", "")
    target_id = item.get("target_id", "")
    field_path = item.get("field_path", "")
    current_value = str(item.get("current_value", ""))
    reason = item.get("reason", "")

    with st.expander(f"[{target_type}] {field_path or target_id} — {reason}"):
        cols = st.columns([2, 1])
        with cols[0]:
            new_value = st.text_input("修正值", value=current_value, key=f"new_val_{idx}")
        with cols[1]:
            status = st.selectbox("复核结论", ["reviewed", "pending", "escalated"],
                                  key=f"status_{idx}",
                                  format_func=lambda x: {"reviewed": "已复核", "pending": "待定", "escalated": "升级"}[x])

        comment = st.text_input("备注", key=f"comment_{idx}")

        if st.button("提交", key=f"submit_{idx}"):
            ok = _submit_review(
                target_type, target_id, field_path,
                current_value, new_value, status,
                reviewer_name, comment,
            )
            if ok:
                st.success("复核意见已提交")
                st.session_state.review_items = [i for i in items if i["target_id"] != target_id]
                st.rerun()
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.web.pages.review import _fetch_review_items; print('review OK')"
```

- [ ] **Step 3: Commit**

---

### Task 7: 底稿下载页（download.py）

**Files:**
- Create: `D:\AI\Codex\auditFlow\app\web\pages\download.py`

```python
from __future__ import annotations

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("工作底稿下载")

task_id = st.text_input("任务 ID", placeholder="输入任务 ID 获取底稿")

if not task_id:
    st.info("输入任务 ID 获取工作底稿")
    st.stop()


def _fetch_markdown() -> str | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/markdown"), headers=api_headers(), timeout=30)
        if r.is_success:
            return r.text
        st.error(f"获取 Markdown 底稿失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


def _download_excel() -> bytes | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/excel"), headers=api_headers(), timeout=30)
        if r.is_success:
            return r.content
        st.error(f"获取 Excel 底稿失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


# --- Markdown ---
st.subheader("Markdown 工作底稿")
if st.button("加载 Markdown 预览"):
    md = _fetch_markdown()
    if md:
        st.session_state.md_content = md
        st.markdown(md)
    else:
        st.warning("无法加载 Markdown 底稿（可能该任务尚未完成处理）")

if st.session_state.get("md_content"):
    st.download_button(
        "下载 Markdown",
        data=st.session_state.md_content,
        file_name=f"workpaper_{task_id}.md",
        mime="text/markdown",
    )

st.divider()

# --- Excel ---
st.subheader("Excel 工作底稿")
if st.button("下载 Excel"):
    xlsx = _download_excel()
    if xlsx:
        st.download_button(
            "点击下载 Excel",
            data=xlsx,
            file_name=f"workpaper_{task_id}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        st.warning("无法获取 Excel 底稿（可能该任务尚未完成处理）")
```

- [ ] **Step 1: 写入文件**

- [ ] **Step 2: 验证导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "from app.web.pages.download import _fetch_markdown; print('download OK')"
```

- [ ] **Step 3: Commit**

---

### Task 8: 全量导入验证 + 启动冒烟测试

- [ ] **Step 1: 验证所有页面模块可导入**

```bash
cd D:/AI/Codex/auditFlow && python -c "
from app.web.app import api_url, api_headers
from app.web.pages.upload import _create_task
from app.web.pages.dashboard import _fetch_tasks
from app.web.pages.detail import _fetch
from app.web.pages.review import _fetch_review_items
from app.web.pages.download import _fetch_markdown
print('All web modules OK')
"
```

- [ ] **Step 2: 启动后端 + Streamlit 冒烟测试**

```bash
# Terminal 1: Backend
cd D:/AI/Codex/auditFlow && python -m uvicorn app.main:app --port 8000 &

# Terminal 2: Streamlit
cd D:/AI/Codex/auditFlow && timeout 8 python -m streamlit run app/web/app.py --server.port 8501 2>&1 || true
```

- [ ] **Step 3: 运行全部测试确保无回归**

```bash
cd D:/AI/Codex/auditFlow && python -m pytest tests/ -v
```

Expected: 29 passed.

- [ ] **Step 4: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add -A && git commit -m "feat: complete Plan D - Streamlit frontend with 5 pages"
```

---

## Plan D 验收标准

- [ ] Streamlit 应用可启动，侧边栏导航可用
- [ ] 新建任务页：创建任务 + 上传凭证/附件 + 启动处理，三步串联
- [ ] 任务列表页：分页、状态筛选、跳转详情
- [ ] 任务详情页：5 个标签页展示基本信息/单据实例/匹配/规则/风险，可加载证据链
- [ ] 人工复核页：加载复核队列、逐项修正提交
- [ ] 底稿下载页：Markdown 预览+下载、Excel 下载
- [ ] 后端测试 29/29 无回归
