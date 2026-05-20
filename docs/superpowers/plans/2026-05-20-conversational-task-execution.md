# 对话式任务执行流实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将新建任务页改造为内联执行台，用户点击"创建并处理"后不跳转页面，在当前页下方通过对话式输出流实时查看每个处理阶段的进展和结果，完成后直接下载底稿。

**Architecture:** 前端新增 `execution_messages.py` 纯函数模块，将任务状态、运行进度、文件数、识别结果、匹配、规则、风险等数据转化为结构化消息。upload 页底部新增轮询刷新机制，定时拉取 `/runs` 和各结果端点更新输出流。后端无需改动，复用现有 API。导航从5页精简为3页（新建任务、任务列表、人工复核），底稿下载改为内嵌动作。

**Tech Stack:** Streamlit, httpx, FastAPI 轮询, pytest

---

## 文件结构

| 操作 | 路径 | 职责 |
| --- | --- | --- |
| 新建 | `app/web/execution_messages.py` | 纯函数：运行阶段映射 + 对话式消息生成 |
| 改造 | `app/web/pages/upload.py` | 表单提交后不跳转，下方展示执行输出流 + 轮询刷新 |
| 改造 | `app/web/app.py` | 主导航精简为3项，移除"底稿下载"和"任务详情" |
| 改造 | `app/web/pages/dashboard.py` | 定位为历史记录视图，简化筛选器 |
| 改造 | `app/web/pages/detail.py` | 定位为归档追溯视图，从任务列表跳入 |
| 改造 | `app/web/pages/download.py` | 降级为兼容入口，不在主导航显示 |
| 测试 | `tests/test_web_execution_messages.py` | 验证消息生成逻辑 |

---

### Task 1: 新建执行消息构建器

**Files:**
- Create: `app/web/execution_messages.py`
- Test: `tests/test_web_execution_messages.py`

- [ ] **Step 1: 编写失败测试**

创建 `tests/test_web_execution_messages.py`:

```python
from app.web.execution_messages import build_execution_messages, stage_from_run


def test_stage_from_run_maps_known_steps():
    assert stage_from_run({"current_step": "凭证识别", "progress": 20}) == "AI 识别"
    assert stage_from_run({"current_step": "附件分类和识别 (1/3)", "progress": 35}) == "AI 识别"
    assert stage_from_run({"current_step": "凭证与单据匹配", "progress": 70}) == "匹配关系"
    assert stage_from_run({"current_step": "规则校验", "progress": 80}) == "规则校验"
    assert stage_from_run({"current_step": "AI风险分析", "progress": 90}) == "风险分析"
    assert stage_from_run({"current_step": "底稿生成", "progress": 95}) == "底稿生成"
    assert stage_from_run(None) == "任务创建"


def test_build_messages_running_task():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "running"},
        files={"voucher_count": 2, "attachment_count": 3},
        latest_run={"run_id": "r1", "status": "running", "current_step": "规则校验", "progress": 80},
        stats={},
        outputs={},
    )
    assert messages[0]["type"] == "user_request"
    assert "2 个凭证文件、3 个附件文件" in messages[0]["content"]
    assert any(m["type"] == "system_status" and "规则校验" in m["content"] for m in messages)


def test_build_messages_completed_task_with_download():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "completed"},
        files={"voucher_count": 1, "attachment_count": 1},
        latest_run={"run_id": "r1", "status": "completed", "current_step": "完成", "progress": 100},
        stats={"risk_level": "中"},
        outputs={"excel_ready": True, "md_ready": True},
    )
    assert any(m["type"] == "download_ready" for m in messages)


def test_build_messages_failed_task_shows_error():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "failed"},
        files={"voucher_count": 1, "attachment_count": 1},
        latest_run={"run_id": "r1", "status": "failed", "current_step": "附件识别", "progress": 30, "error": "AI 服务错误"},
        stats={},
        outputs={},
    )
    assert any(m["type"] == "error" and "附件识别" in m["content"] for m in messages)
    assert any("AI 服务错误" in m["content"] for m in messages)


def test_build_messages_needs_review():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "needs_review"},
        files={"voucher_count": 1, "attachment_count": 2},
        latest_run={"run_id": "r1", "status": "completed", "current_step": "完成", "progress": 100},
        stats={"review_required": 3},
        outputs={},
    )
    assert any(m["type"] == "review_required" and "3 项" in m["content"] for m in messages)


def test_build_messages_with_all_stage_stats():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "running"},
        files={"voucher_count": 1, "attachment_count": 2},
        latest_run={"status": "running", "current_step": "AI风险分析", "progress": 90},
        stats={
            "voucher_instances": 1, "voucher_lines": 4,
            "document_instances": 6,
            "match_count": 4, "review_required": 2,
            "rule_pass": 5, "rule_warn": 1, "rule_fail": 1,
            "risk_level": "中",
        },
        outputs={},
    )
    contents = "\n".join(m["content"] for m in messages)
    assert "已识别 1 张凭证" in contents
    assert "4 条凭证分录" in contents
    assert "6 个附件单据实例" in contents
    assert "4 条匹配关系" in contents
    assert "5 条通过" in contents
    assert "1 条警告" in contents
    assert "1 条失败" in contents
    assert "风险等级：中" in contents
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_web_execution_messages.py -v`
Expected: FAIL — `app.web.execution_messages` 不存在

- [ ] **Step 3: 实现消息构建器**

创建 `app/web/execution_messages.py`:

```python
from __future__ import annotations

from typing import Any


def stage_from_run(run: dict[str, Any] | None) -> str:
    """根据运行状态推断当前阶段名称。"""
    if not run:
        return "任务创建"
    step = run.get("current_step") or ""
    if any(k in step for k in ("凭证识别", "附件识别", "附件分类", "文件预处理")):
        return "AI 识别"
    if "匹配" in step:
        return "匹配关系"
    if "规则" in step:
        return "规则校验"
    if "风险" in step:
        return "风险分析"
    if "底稿" in step or step == "完成":
        return "底稿生成"
    if "等待" in step:
        return "AI 识别"
    progress = int(run.get("progress") or 0)
    if progress >= 90:
        return "底稿生成"
    if progress >= 80:
        return "风险分析"
    if progress >= 70:
        return "规则校验"
    if progress >= 60:
        return "匹配关系"
    if progress >= 10:
        return "AI 识别"
    return "文件上传"


def _msg(msg_type: str, content: str, stage: str) -> dict[str, str]:
    return {"type": msg_type, "content": content, "stage": stage}


def build_execution_messages(
    *,
    task: dict[str, Any] | None,
    files: dict[str, Any],
    latest_run: dict[str, Any] | None,
    stats: dict[str, Any],
    outputs: dict[str, Any],
) -> list[dict[str, str]]:
    """将任务状态数据转化为对话式消息列表。"""
    if not task:
        return []

    task_id = task.get("task_id") or task.get("id") or ""
    vc = int(files.get("voucher_count") or 0)
    ac = int(files.get("attachment_count") or 0)
    messages: list[dict[str, str]] = []

    # 任务创建
    messages.append(_msg("user_request", f"创建抽凭任务，上传 {vc} 个凭证文件、{ac} 个附件文件。", "任务创建"))
    messages.append(_msg("stage_result", f"任务已创建，任务编号 {task_id}。", "任务创建"))

    # 文件上传
    if vc or ac:
        messages.append(_msg("stage_result", f"已接收 {vc} 个凭证文件、{ac} 个附件文件。", "文件上传"))
    else:
        messages.append(_msg("warning", "尚未接收凭证文件或附件文件。", "文件上传"))

    # AI 识别
    vi = stats.get("voucher_instances")
    vl = stats.get("voucher_lines")
    if vi is not None or vl is not None:
        messages.append(_msg("stage_result", f"已识别 {vi or 0} 张凭证、{vl or 0} 条凭证分录。", "AI 识别"))

    di = stats.get("document_instances")
    if di is not None:
        messages.append(_msg("stage_result", f"已拆分 {di} 个附件单据实例。", "AI 识别"))

    # 匹配关系
    mc = stats.get("match_count")
    if mc is not None:
        rr = int(stats.get("review_required") or 0)
        messages.append(_msg("stage_result", f"已生成 {mc} 条匹配关系，{rr} 条需要复核。", "匹配关系"))

    # 规则校验
    rp = stats.get("rule_pass")
    if rp is not None:
        rw = int(stats.get("rule_warn") or 0)
        rf = int(stats.get("rule_fail") or 0)
        messages.append(_msg("stage_result", f"规则校验完成：{rp} 条通过、{rw} 条警告、{rf} 条失败。", "规则校验"))

    # 风险分析
    rl = stats.get("risk_level")
    if rl:
        messages.append(_msg("stage_result", f"风险等级：{rl}。", "风险分析"))

    # 进行中状态
    current_stage = stage_from_run(latest_run)
    if latest_run and latest_run.get("status") in ("queued", "running", "preprocessing"):
        step = latest_run.get("current_step") or current_stage
        messages.append(_msg("system_status", f"正在执行：{step}", current_stage))

    # 复核
    review_count = int(stats.get("review_required") or 0)
    if task.get("status") == "needs_review" or review_count > 0:
        messages.append(_msg("review_required", f"需要人工复核 {review_count} 项。", "复核判断"))

    # 失败
    if latest_run and latest_run.get("status") == "failed":
        failed_step = latest_run.get("current_step") or current_stage
        error = latest_run.get("error") or "未提供错误详情"
        messages.append(_msg("error", f"{failed_step}失败。原因：{error}", current_stage))

    # 底稿下载
    if outputs.get("excel_ready") or outputs.get("md_ready"):
        labels = []
        if outputs.get("md_ready"):
            labels.append("Markdown")
        if outputs.get("excel_ready"):
            labels.append("Excel")
        messages.append(_msg("download_ready", f"底稿已生成。可下载：{'、'.join(labels)}", "底稿生成"))

    return messages
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_web_execution_messages.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add app/web/execution_messages.py tests/test_web_execution_messages.py
git commit -m "feat: add execution message builder for conversational task flow"
```

---

### Task 2: 改造新建任务页为内联执行台

**Files:**
- Modify: `app/web/pages/upload.py`
- Test: `tests/test_web_execution_messages.py`

这是核心改动。upload.py 在用户点击"创建并处理"后，不再跳转或提示"前往任务列表"，而是在页面下方展示对话式输出流，并通过 `st.rerun()` + `st.session_state` 轮询刷新。

- [ ] **Step 1: 在 upload.py 添加 API 查询辅助函数**

在 `upload.py` 的 `_start_run` 函数后面添加：

```python
def _get_task(task_id: str) -> dict:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data") or {}
    except Exception:
        pass
    return {}


def _get_files_summary(task_id: str) -> dict:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/files"), headers=api_headers(), timeout=10)
        if not r.is_success:
            return {"voucher_count": 0, "attachment_count": 0}
        items = (r.json().get("data") or {}).get("items") or []
        return {
            "voucher_count": sum(1 for f in items if f.get("role") == "voucher"),
            "attachment_count": sum(1 for f in items if f.get("role") == "attachment"),
        }
    except Exception:
        return {"voucher_count": 0, "attachment_count": 0}


def _get_latest_run(task_id: str) -> dict | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/runs"), headers=api_headers(), timeout=10)
        if not r.is_success:
            return None
        items = (r.json().get("data") or {}).get("items") or []
        return items[0] if items else None
    except Exception:
        return None


def _get_stats(task_id: str) -> dict:
    stats: dict = {}
    endpoints = [
        ("document_instances", f"/tasks/{task_id}/document-instances", "items"),
        ("matches", f"/tasks/{task_id}/matches", "items"),
        ("rules", f"/tasks/{task_id}/rule-results", "items"),
        ("risk", f"/tasks/{task_id}/risk-analysis", None),
        ("reviews", f"/tasks/{task_id}/review-items", "items"),
    ]
    for key, path, items_key in endpoints:
        try:
            r = httpx.get(api_url(path), headers=api_headers(), timeout=10)
            if not r.is_success:
                continue
            data = r.json().get("data") or {}
            if key == "document_instances":
                stats["document_instances"] = len(data.get("items") or [])
            elif key == "matches":
                items = data.get("items") or []
                stats["match_count"] = len(items)
            elif key == "rules":
                items = data.get("items") or []
                stats["rule_pass"] = sum(1 for r in items if r.get("status") == "pass")
                stats["rule_warn"] = sum(1 for r in items if r.get("status") == "warn")
                stats["rule_fail"] = sum(1 for r in items if r.get("status") == "fail")
            elif key == "risk":
                stats["risk_level"] = data.get("overall_risk_level")
            elif key == "reviews":
                stats["review_required"] = len(data.get("items") or [])
        except Exception:
            pass
    return stats


def _get_outputs(task_id: str) -> dict:
    """检查底稿是否已生成。"""
    outputs: dict = {}
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/markdown"), headers=api_headers(), timeout=5)
        outputs["md_ready"] = r.is_success
    except Exception:
        outputs["md_ready"] = False
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/excel"), headers={"Authorization": api_headers()["Authorization"]}, timeout=5)
        outputs["excel_ready"] = r.is_success
    except Exception:
        outputs["excel_ready"] = False
    return outputs
```

- [ ] **Step 2: 添加执行输出流渲染函数**

在 upload.py 添加 import 和渲染函数：

```python
from execution_messages import build_execution_messages


MSG_ICONS = {
    "user_request": "👤",
    "system_status": "🔄",
    "stage_result": "✅",
    "warning": "⚠️",
    "error": "❌",
    "review_required": "🔍",
    "download_ready": "📥",
}


def _render_execution_stream(task_id: str) -> None:
    """渲染对话式任务执行输出流。"""
    task = _get_task(task_id)
    files = _get_files_summary(task_id)
    latest_run = _get_latest_run(task_id)
    stats = _get_stats(task_id)
    outputs = _get_outputs(task_id)

    messages = build_execution_messages(
        task=task, files=files, latest_run=latest_run, stats=stats, outputs=outputs,
    )

    for msg in messages:
        icon = MSG_ICONS.get(msg["type"], "💬")
        if msg["type"] == "error":
            st.error(f"{icon} {msg['content']}")
        elif msg["type"] == "warning":
            st.warning(f"{icon} {msg['content']}")
        elif msg["type"] == "review_required":
            st.warning(f"{icon} {msg['content']}")
        elif msg["type"] == "download_ready":
            st.success(f"{icon} {msg['content']}")
        else:
            role = "user" if msg["type"] == "user_request" else "assistant"
            with st.chat_message(role):
                st.write(msg["content"])

    # 底稿下载按钮
    task_status = task.get("status", "")
    if task_status in ("completed", "needs_review"):
        col1, col2, col3 = st.columns(3)
        with col1:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/markdown"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Markdown 底稿",
                        data=r.text,
                        file_name=f"工作底稿_{task_id}.md",
                        mime="text/markdown",
                        key=f"exec_dl_md_{task_id}",
                    )
            except Exception:
                st.caption("Markdown 底稿暂不可用")
        with col2:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/excel"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Excel 底稿",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"exec_dl_xlsx_{task_id}",
                    )
            except Exception:
                st.caption("Excel 底稿暂不可用")
        with col3:
            if st.button("查看详情", key=f"exec_detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")

    # 复核入口
    if task_status == "needs_review":
        if st.button("进入人工复核", key=f"exec_review_{task_id}"):
            st.switch_page("pages/review.py")

    # 失败重试
    if latest_run and latest_run.get("status") == "failed":
        col1, col2 = st.columns(2)
        with col1:
            if st.button("重试处理", type="primary", key=f"exec_retry_{task_id}"):
                _start_run(task_id)
                st.rerun()
        with col2:
            if st.button("查看详情", key=f"exec_fail_detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")

    # 处理中自动刷新
    if latest_run and latest_run.get("status") in ("queued", "running", "preprocessing"):
        if st.button("刷新进度", key=f"exec_refresh_{task_id}"):
            st.rerun()
        st.caption("💡 点击「刷新进度」更新执行状态")
```

- [ ] **Step 3: 修改 render() 函数，提交后展示输出流**

将 upload.py 的 `render()` 函数替换为：

```python
def render() -> None:
    init_session_state()
    st.title("新建抽凭任务")

    with st.form("new_task_form"):
        st.subheader("基本信息")
        col1, col2 = st.columns(2)
        with col1:
            project_name = st.text_input("任务名称", placeholder="例如: 2025年度审计")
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
            st.error("请至少填写任务名称和被审计单位")
        else:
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
            st.session_state.current_execution_task_id = task_id

            if voucher_file or attachment_files:
                with st.spinner("上传文件..."):
                    ok = _upload_files(task_id, voucher_file, attachment_files)
                if not ok:
                    st.warning("文件上传失败，可稍后重新上传")
                    st.stop()

            with st.spinner("启动处理..."):
                run_data = _start_run(task_id)

    # 执行输出流
    exec_task_id = st.session_state.get("current_execution_task_id")
    if exec_task_id:
        st.divider()
        st.subheader("任务执行输出流")
        _render_execution_stream(exec_task_id)
```

- [ ] **Step 4: 运行导入检查**

Run: `python -c "import sys; sys.path.insert(0, 'app/web'); from pages import upload; print('ok')"`
Expected: `ok`

- [ ] **Step 5: 运行消息构建器测试**

Run: `python -m pytest tests/test_web_execution_messages.py -v`
Expected: 全部 PASS

- [ ] **Step 6: 提交**

```bash
git add app/web/pages/upload.py
git commit -m "feat: convert upload page to inline execution console"
```

---

### Task 3: 精简导航和调整页面定位

**Files:**
- Modify: `app/web/app.py`
- Modify: `app/web/pages/dashboard.py`
- Modify: `app/web/pages/download.py`

- [ ] **Step 1: 精简主导航**

修改 `app/web/app.py`，将 `st.navigation` 改为：

```python
    pg = st.navigation([
        st.Page("pages/upload.py", title="新建任务", icon="📤"),
        st.Page("pages/dashboard.py", title="任务列表", icon="📋"),
        st.Page("pages/review.py", title="人工复核", icon="✅"),
    ])
```

移除"任务详情"和"底稿下载"的主导航入口。任务详情页从任务列表跳转进入。

- [ ] **Step 2: 调整任务列表为历史记录视图**

修改 `app/web/pages/dashboard.py` 中的筛选器部分，将 `st.multiselect` 改为 `st.selectbox`：

```python
    STATUS_FILTER_OPTIONS = {
        "全部": None,
        "处理中": ["running", "files_uploaded", "created"],
        "待复核": ["needs_review"],
        "已完成": ["completed"],
        "失败": ["failed"],
        "已取消": ["cancelled"],
    }

    with col1:
        filter_label = st.selectbox(
            "状态筛选",
            list(STATUS_FILTER_OPTIONS.keys()),
            index=0,
        )

    selected_statuses = STATUS_FILTER_OPTIONS.get(filter_label)
    if selected_statuses:
        items = [t for t in items if t.get("status", "") in selected_statuses]
```

同时删除原有的 `status_filter = st.multiselect(...)` 代码块，替换为上述逻辑。

- [ ] **Step 3: 降级底稿下载页**

在 `app/web/pages/download.py` 的 `render()` 函数开头添加：

```python
    st.info("底稿下载已移入新建任务执行流和任务详情页。本页仅保留兼容入口。")
```

- [ ] **Step 4: 运行导入检查**

Run: `python -c "import sys; sys.path.insert(0, 'app/web'); import app; print('ok')"`
Expected: `ok`

- [ ] **Step 5: 提交**

```bash
git add app/web/app.py app/web/pages/dashboard.py app/web/pages/download.py
git commit -m "feat: simplify navigation, reposition dashboard as history view"
```

---

### Task 4: 调整任务详情页为归档追溯视图

**Files:**
- Modify: `app/web/pages/detail.py`

任务详情页不再作为查看进度的主入口（已移至新建任务页输出流），改为归档和追溯视图。需要增加说明文案，确保从任务列表跳入可用。

- [ ] **Step 1: 更新详情页标题和说明**

修改 `app/web/pages/detail.py` 的 `render()` 函数：

将：
```python
    st.title("任务详情")
```

改为：
```python
    st.title("任务详情（归档追溯）")
```

- [ ] **Step 2: 修复任务 ID 输入方式**

将手动输入 task_id 改为优先从 session_state 读取：

```python
    default_id = st.session_state.get("selected_task", "")
    task_id = st.text_input(
        "任务 ID",
        value=default_id,
        placeholder="输入任务 ID 或从任务列表跳转",
    )
```

这段代码和当前一致，无需改动。确认 `st.switch_page("pages/detail.py")` 在 dashboard 中设置了 `st.session_state.selected_task`。

- [ ] **Step 3: 在任务列表页添加跳转确认**

确保 `app/web/pages/dashboard.py` 中的"查看详情"按钮使用 `st.switch_page`：

```python
            with cols[4]:
                if st.button("查看详情", key=f"detail_{task_id}"):
                    st.session_state.selected_task = task_id
                    st.switch_page("pages/detail.py")
```

当前代码已有此逻辑，确认无需改动。

- [ ] **Step 4: 运行导入检查**

Run: `python -c "import sys; sys.path.insert(0, 'app/web'); from pages import detail; print('ok')"`
Expected: `ok`

- [ ] **Step 5: 提交**

```bash
git add app/web/pages/detail.py
git commit -m "feat: reposition detail page as archive/traceability view"
```

---

### Task 5: 验证

**Files:** None

- [ ] **Step 1: 运行前端辅助测试**

Run: `python -m pytest tests/test_web_execution_messages.py tests/test_web_shared.py -v`
Expected: 全部 PASS

- [ ] **Step 2: 运行全量测试**

Run: `python -m pytest tests/ -v`
Expected: 全部 PASS

- [ ] **Step 3: 启动前端进行可视化验证**

Run: `python -m streamlit run app/web/app.py`

验证项：
1. 主导航只有3项：新建任务、任务列表、人工复核
2. 新建任务页填写信息上传文件后点击"创建并处理"，页面不跳转
3. 页面下方出现"任务执行输出流"区域，显示对话式消息
4. 点击"刷新进度"可更新执行状态
5. 任务完成后出现底稿下载按钮和"查看详情"按钮
6. 任务失败时显示错误信息和"重试处理"按钮
7. 任务列表页可筛选和跳转详情页

- [ ] **Step 4: 如有修复则提交**

```bash
git add -A
git commit -m "fix: stabilize conversational execution flow after verification"
```

---

## 自查清单

**1. 需求覆盖：**
- 新建任务页停留不跳转 → Task 2
- 对话式输出流每个阶段都有消息 → Task 1 + Task 2
- 需要复核状态展示 → Task 1 测试 + Task 2 渲染
- 已完成展示下载按钮 → Task 2
- 失败保留已完成消息 + 展示重试 → Task 1 + Task 2
- 任务列表为历史记录 → Task 3
- 任务详情为归档追溯 → Task 4
- 底稿下载不在主导航 → Task 3

**2. 占位符扫描：** 无 TODO/TBD/待定。所有代码均完整。

**3. 类型一致性：** 消息字典统一使用 `type`/`content`/`stage` 三个键。session_state 使用 `current_execution_task_id`。规则状态使用 `pass`/`warn`/`fail`（与后端 `rules.py` 中 `RuleResult.status` 一致）。
