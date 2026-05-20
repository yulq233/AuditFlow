# Task Execution Flow Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the fixed-tab task detail page with a stage-aware execution flow page that shows task progress through business stages, and make failed tasks visible by default in the task list.

**Architecture:** Add a `GET /tasks/{task_id}/runs` backend endpoint for listing runs by task. Build a frontend stage-derivation module (`stages.py`) that maps task status + latest run state to 7 business stages. Replace the detail page with a vertical flow layout that conditionally renders stage content based on which stages have started or completed. Update the dashboard default filter to include failed/cancelled statuses.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (async), Pydantic, Streamlit, httpx

---

## File Structure

| Action | Path | Responsibility |
|--------|------|----------------|
| Modify | `app/routers/runs.py` | Add `GET /tasks/{task_id}/runs` endpoint |
| Modify | `app/services/run.py` | Add `list_task_runs()` service function |
| Modify | `app/schemas/run.py` | Add `RunListItemResponse` schema |
| Create | `app/web/stages.py` | Pure functions: stage derivation from task/run state |
| Create | `tests/test_stages.py` | Unit tests for stage derivation logic |
| Modify | `tests/test_runs.py` | Integration test for new runs-list endpoint |
| Modify | `app/web/pages/detail.py` | Replace tab layout with stage-based flow page |
| Modify | `app/web/pages/dashboard.py` | Change default filter to include failed/cancelled |
| Modify | `app/web/pages/upload.py` | Rename "项目名称" label to "任务名称" |

---

### Task 1: Backend — List Runs for a Task

**Files:**
- Modify: `app/services/run.py`
- Modify: `app/schemas/run.py`
- Modify: `app/routers/runs.py`
- Modify: `tests/test_runs.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_runs.py`:

```python
@pytest.mark.asyncio
async def test_list_task_runs(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)

    resp = await client.get(f"/api/v1/tasks/{task_id}/runs", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data
    assert len(data["items"]) >= 1
    item = data["items"][0]
    assert item["task_id"] == task_id
    assert "run_id" in item
    assert "status" in item
    assert "progress" in item
    assert "current_step" in item


@pytest.mark.asyncio
async def test_list_task_runs_not_found(client, auth_headers):
    resp = await client.get("/api/v1/tasks/nonexistent/runs", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_task_runs_ordered_by_newest(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp1 = await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)
    run_id_1 = resp1.json()["data"]["run_id"]

    # Cancel first run so a second can be created
    await client.post(f"/api/v1/tasks/{task_id}/runs/{run_id_1}/cancel", headers=auth_headers)

    resp2 = await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)
    run_id_2 = resp2.json()["data"]["run_id"]

    list_resp = await client.get(f"/api/v1/tasks/{task_id}/runs", headers=auth_headers)
    items = list_resp.json()["data"]["items"]
    assert items[0]["run_id"] == run_id_2
    assert items[1]["run_id"] == run_id_1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_runs.py::test_list_task_runs -v`
Expected: FAIL — 404 or 405 because `GET /tasks/{task_id}/runs` doesn't exist yet

- [ ] **Step 3: Add `RunListItemResponse` schema**

Add to `app/schemas/run.py`:

```python
class RunListItemResponse(BaseModel):
    task_id: str
    run_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
```

- [ ] **Step 4: Add `list_task_runs` service function**

Add to `app/services/run.py` after `get_task_run`:

```python
async def list_task_runs(db: AsyncSession, task_id: str) -> list[Run]:
    result = await db.execute(
        select(Run).where(Run.task_id == task_id).order_by(Run.created_at.desc())
    )
    return list(result.scalars().all())
```

Add import at top of `app/services/run.py` (the `Run` import already exists):

```python
from app.models.run import Run
```

- [ ] **Step 5: Add `GET /tasks/{task_id}/runs` endpoint**

Add to `app/routers/runs.py` before the `create_run` endpoint:

```python
@router.get("/tasks/{task_id}/runs")
async def list_runs(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    runs = await run_service.list_task_runs(db, task_id)
    return ApiResponse.ok({
        "items": [
            RunListItemResponse(
                task_id=r.task_id,
                run_id=r.id,
                status=r.status,
                progress=r.progress,
                current_step=r.current_step,
                started_at=r.started_at,
                finished_at=r.finished_at,
                error=r.error,
            )
            for r in runs
        ],
        "total": len(runs),
    })
```

Add import at top of `app/routers/runs.py`:

```python
from app.schemas.run import RunCreateRequest, RunStatusResponse, RunListItemResponse
```

- [ ] **Step 6: Run test to verify it passes**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_runs.py::test_list_task_runs tests/test_runs.py::test_list_task_runs_not_found tests/test_runs.py::test_list_task_runs_ordered_by_newest -v`
Expected: All 3 PASS

- [ ] **Step 7: Run existing run tests for regression**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_runs.py -v`
Expected: All tests PASS

- [ ] **Step 8: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/services/run.py app/schemas/run.py app/routers/runs.py tests/test_runs.py && git commit -m "feat: add GET /tasks/{task_id}/runs endpoint for listing runs"
```

---

### Task 2: Frontend — Stage Derivation Logic

**Files:**
- Create: `app/web/stages.py`
- Create: `tests/test_stages.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_stages.py`:

```python
from app.web.stages import derive_stages, StageStatus


def test_created_task_only_first_stage_done():
    stages = derive_stages(task_status="created", latest_run=None)
    assert stages[0].status == StageStatus.COMPLETED   # 任务创建
    assert stages[1].status == StageStatus.NOT_STARTED  # 文件上传
    for s in stages[2:]:
        assert s.status == StageStatus.NOT_STARTED


def test_files_uploaded_first_two_stages_done():
    stages = derive_stages(task_status="files_uploaded", latest_run=None)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.COMPLETED
    assert stages[2].status == StageStatus.NOT_STARTED  # AI识别


def test_running_with_ai_step():
    run = {"status": "running", "progress": 30, "current_step": "附件识别", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[0].status == StageStatus.COMPLETED   # 任务创建
    assert stages[1].status == StageStatus.COMPLETED   # 文件上传
    assert stages[2].status == StageStatus.IN_PROGRESS  # AI识别
    assert stages[3].status == StageStatus.NOT_STARTED  # 匹配关系


def test_running_with_match_step():
    run = {"status": "running", "progress": 70, "current_step": "凭证与单据匹配", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[2].status == StageStatus.COMPLETED   # AI识别
    assert stages[3].status == StageStatus.IN_PROGRESS  # 匹配关系


def test_running_with_rules_step():
    run = {"status": "running", "progress": 80, "current_step": "规则校验", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[3].status == StageStatus.COMPLETED   # 匹配关系
    assert stages[4].status == StageStatus.IN_PROGRESS  # 规则校验


def test_running_with_risk_step():
    run = {"status": "running", "progress": 90, "current_step": "AI风险分析", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[4].status == StageStatus.COMPLETED   # 规则校验
    assert stages[5].status == StageStatus.IN_PROGRESS  # 风险分析


def test_running_with_workpaper_step():
    run = {"status": "running", "progress": 95, "current_step": "底稿生成", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[5].status == StageStatus.COMPLETED   # 风险分析
    assert stages[6].status == StageStatus.IN_PROGRESS  # 底稿生成


def test_failed_run_maps_to_failed_stage():
    run = {"status": "failed", "progress": 35, "current_step": "附件识别", "error": "AI timeout"}
    stages = derive_stages(task_status="failed", latest_run=run)
    assert stages[2].status == StageStatus.FAILED  # AI识别
    assert stages[2].error == "AI timeout"
    assert stages[3].status == StageStatus.NOT_STARTED


def test_completed_all_stages_done():
    run = {"status": "completed", "progress": 100, "current_step": "完成", "error": None}
    stages = derive_stages(task_status="completed", latest_run=run)
    for s in stages:
        assert s.status == StageStatus.COMPLETED


def test_cancelled_marks_current_as_not_started():
    run = {"status": "cancelled", "progress": 50, "current_step": "附件识别", "error": None}
    stages = derive_stages(task_status="cancelled", latest_run=run)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.COMPLETED
    # Cancelled during AI识别: AI识别 and after are NOT_STARTED
    assert stages[2].status == StageStatus.NOT_STARTED
    for s in stages[3:]:
        assert s.status == StageStatus.NOT_STARTED


def test_unknown_step_falls_back_gracefully():
    run = {"status": "running", "progress": 50, "current_step": "未知步骤", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    # With progress 50, falls back to AI识别 stage as in-progress
    assert stages[2].status == StageStatus.IN_PROGRESS
    assert stages[2].current_step == "未知步骤"


def test_needs_review_all_stages_done():
    run = {"status": "completed", "progress": 100, "current_step": "完成", "error": None}
    stages = derive_stages(task_status="needs_review", latest_run=run)
    for s in stages:
        assert s.status == StageStatus.COMPLETED
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_stages.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.web.stages'`

- [ ] **Step 3: Implement stage derivation module**

Create `app/web/stages.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StageStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class StageInfo:
    key: str
    label: str
    status: StageStatus
    current_step: str | None = None
    error: str | None = None


STAGE_ORDER = [
    ("creation", "任务创建"),
    ("upload", "文件上传"),
    ("recognition", "AI 识别"),
    ("matching", "匹配关系"),
    ("rules", "规则校验"),
    ("risk", "风险分析"),
    ("workpaper", "底稿生成"),
]

# Map run current_step text to stage key
_STEP_TO_STAGE: dict[str, str] = {
    "文件预处理": "recognition",
    "凭证识别": "recognition",
    "附件识别": "recognition",
    "凭证与单据匹配": "matching",
    "规则校验": "rules",
    "AI风险分析": "risk",
    "底稿生成": "workpaper",
    "完成": "workpaper",
    "等待处理": "recognition",
}

# Stage key to its index in STAGE_ORDER
_STAGE_INDEX = {key: i for i, (key, _) in enumerate(STAGE_ORDER)}


def _step_to_stage_key(current_step: str | None) -> str | None:
    if not current_step:
        return None
    return _STEP_TO_STAGE.get(current_step)


def _infer_stage_from_progress(progress: int) -> str:
    if progress <= 0:
        return "recognition"
    if progress <= 60:
        return "recognition"
    if progress <= 75:
        return "matching"
    if progress <= 85:
        return "rules"
    if progress <= 95:
        return "risk"
    return "workpaper"


def derive_stages(
    task_status: str,
    latest_run: dict | None,
) -> list[StageInfo]:
    stages: list[StageInfo] = [
        StageInfo(key=key, label=label, status=StageStatus.NOT_STARTED)
        for key, label in STAGE_ORDER
    ]

    # Stage 0: 任务创建 — always completed if task exists
    stages[0].status = StageStatus.COMPLETED

    # Stage 1: 文件上传
    if task_status in ("files_uploaded", "running", "needs_review", "completed"):
        stages[1].status = StageStatus.COMPLETED

    if task_status == "created":
        return stages

    if task_status == "files_uploaded":
        return stages

    # From here, task has a run
    if latest_run is None:
        return stages

    run_status = latest_run.get("status", "")
    progress = latest_run.get("progress", 0)
    current_step = latest_run.get("current_step")
    error = latest_run.get("error")

    # Determine which stage the run has reached
    stage_key = _step_to_stage_key(current_step)
    if stage_key is None:
        stage_key = _infer_stage_from_progress(progress)

    active_idx = _STAGE_INDEX.get(stage_key, 2)

    if task_status == "cancelled":
        # Stages before upload stay, everything from active onward is NOT_STARTED
        for i in range(2, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status == "failed":
        # Mark all stages before active as completed
        for i in range(2, active_idx):
            stages[i].status = StageStatus.COMPLETED
        # Active stage is FAILED
        stages[active_idx].status = StageStatus.FAILED
        stages[active_idx].current_step = current_step
        stages[active_idx].error = error
        # All after are NOT_STARTED
        for i in range(active_idx + 1, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status in ("running", "preprocessing", "processing"):
        # Mark stages before active as completed
        for i in range(2, active_idx):
            stages[i].status = StageStatus.COMPLETED
        # Active stage is IN_PROGRESS
        stages[active_idx].status = StageStatus.IN_PROGRESS
        stages[active_idx].current_step = current_step
        # All after are NOT_STARTED
        for i in range(active_idx + 1, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status in ("needs_review", "completed"):
        for i in range(len(stages)):
            stages[i].status = StageStatus.COMPLETED
        return stages

    return stages
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_stages.py -v`
Expected: All 12 tests PASS

- [ ] **Step 5: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/web/stages.py tests/test_stages.py && git commit -m "feat: add stage derivation logic for execution flow page"
```

---

### Task 3: Frontend — Replace Detail Page with Execution Flow

**Files:**
- Modify: `app/web/pages/detail.py`

- [ ] **Step 1: Rewrite the detail page**

Replace the entire content of `app/web/pages/detail.py` with:

```python
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state
from stages import derive_stages, StageStatus


def _fetch(task_id: str, endpoint: str) -> dict | list | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}{endpoint}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
    except Exception:
        pass
    return None


def _stage_icon(status: StageStatus) -> str:
    return {
        StageStatus.NOT_STARTED: "⬜",
        StageStatus.IN_PROGRESS: "🔄",
        StageStatus.COMPLETED: "✅",
        StageStatus.FAILED: "❌",
    }.get(status, "⬜")


def _render_creation(stage, task_data):
    if not task_data:
        st.warning("加载失败")
        return
    cols = st.columns(2)
    cols[0].markdown(f"**任务名称:** {task_data.get('project_name', '-')}")
    cols[0].markdown(f"**被审计单位:** {task_data.get('entity_name', '-')}")
    cols[0].markdown(f"**期间:** {task_data.get('period', '-')}")
    cols[1].markdown(f"**抽凭编号:** {task_data.get('sample_no', '-')}")
    cols[1].markdown(f"**任务 ID:** {task_data.get('id', '-')}")
    cols[1].markdown(f"**创建时间:** {(task_data.get('created_at') or '-')[:19]}")


def _render_upload(stage, task_id):
    file_data = _fetch(task_id, "/files")
    if file_data is None:
        # Try the files list endpoint
        st.info("尚未上传文件")
        return
    items = file_data.get("items", []) if isinstance(file_data, dict) else []
    if not items:
        st.info("尚未上传文件")
        return
    vouchers = [f for f in items if f.get("role") == "voucher"]
    attachments = [f for f in items if f.get("role") == "attachment"]
    cols = st.columns(2)
    cols[0].metric("凭证文件", len(vouchers))
    cols[1].metric("附件文件", len(attachments))
    if vouchers:
        st.caption("凭证: " + ", ".join(f.get("file_name", "") for f in vouchers))
    if attachments:
        st.caption("附件: " + ", ".join(f.get("file_name", "") for f in attachments))


def _render_recognition(stage, task_id):
    if stage.status == StageStatus.IN_PROGRESS:
        st.info(f"当前步骤: {stage.current_step or '处理中...'}")
    di_data = _fetch(task_id, "/document-instances")
    if di_data is None:
        if stage.status == StageStatus.COMPLETED:
            st.warning("加载单据实例失败")
        return
    items = di_data.get("items", [])
    if not items:
        if stage.status == StageStatus.COMPLETED:
            st.info("未识别到单据实例")
        return
    st.write(f"共 {len(items)} 个单据实例")
    st.dataframe(items, use_container_width=True)


def _render_matching(stage, task_id):
    match_data = _fetch(task_id, "/matches")
    if match_data is None:
        if stage.status == StageStatus.COMPLETED:
            st.warning("加载匹配关系失败")
        return
    items = match_data.get("items", [])
    if not items:
        st.info("无匹配记录")
        return
    st.write(f"共 {len(items)} 条匹配记录")
    st.dataframe(items, use_container_width=True)


def _render_rules(stage, task_id):
    rules_data = _fetch(task_id, "/rule-results")
    if rules_data is None:
        if stage.status == StageStatus.COMPLETED:
            st.warning("加载规则结果失败")
        return
    items = rules_data.get("items", [])
    if not items:
        st.info("无规则校验结果")
        return
    pass_count = sum(1 for r in items if r.get("status") == "pass")
    warn_count = sum(1 for r in items if r.get("status") == "warn")
    fail_count = sum(1 for r in items if r.get("status") == "fail")
    cols = st.columns(4)
    cols[0].metric("规则总数", len(items))
    cols[1].metric("通过", pass_count)
    cols[2].metric("警告", warn_count)
    cols[3].metric("失败", fail_count)
    for r in items:
        emoji = "✅" if r.get("status") == "pass" else ("⚠️" if r.get("status") == "warn" else "❌")
        with st.expander(f"{emoji} [{r.get('severity', 'N/A')}] {r.get('rule_name', 'N/A')}"):
            st.write(r.get("finding", ""))


def _render_risk(stage, task_id):
    risk_data = _fetch(task_id, "/risk-analysis")
    if risk_data is None:
        if stage.status == StageStatus.COMPLETED:
            st.warning("加载风险分析失败")
        return
    if not risk_data:
        st.info("无风险分析结果")
        return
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


def _render_workpaper(stage, task_id):
    st.info("等待分析完成后生成底稿")
    if stage.status == StageStatus.COMPLETED:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"[下载 Markdown 底稿](/api/v1/tasks/{task_id}/workpapers/markdown)")
        with col2:
            st.markdown(f"[下载 Excel 底稿](/api/v1/tasks/{task_id}/workpapers/excel)")


_STAGE_RENDERERS = {
    "creation": _render_creation,
    "upload": _render_upload,
    "recognition": _render_recognition,
    "matching": _render_matching,
    "rules": _render_rules,
    "risk": _render_risk,
    "workpaper": _render_workpaper,
}


def render() -> None:
    init_session_state()
    st.title("任务详情")

    task_id = st.text_input("任务 ID", value=st.session_state.get("selected_task", ""), placeholder="输入任务 ID")
    if not task_id:
        st.info("输入任务 ID 或从任务列表页面跳转")
        st.stop()

    # Fetch task data
    task_data = _fetch(task_id, "")

    # Fetch latest run
    runs_data = _fetch(task_id, "/runs")
    latest_run = None
    if runs_data and runs_data.get("items"):
        latest_run = runs_data["items"][0]

    task_status = task_data.get("status", "created") if task_data else "created"

    # --- Task Summary ---
    if task_data:
        with st.container():
            cols = st.columns([2, 1])
            with cols[0]:
                st.subheader(task_data.get("project_name") or task_data.get("id", "-"))
                st.caption(f"被审计单位: {task_data.get('entity_name', '-')} | 期间: {task_data.get('period', '-')}")
            with cols[1]:
                status_text = task_status
                if latest_run and task_status == "running":
                    status_text = f"处理中 — {latest_run.get('current_step', '')} ({latest_run.get('progress', 0)}%)"
                elif task_status == "failed" and latest_run:
                    status_text = f"失败 — {latest_run.get('current_step', '')}"
                st.metric("状态", status_text)
                if latest_run and latest_run.get("error"):
                    st.error(latest_run["error"][:200])
    else:
        st.error("任务不存在或加载失败")
        st.stop()

    st.divider()

    # --- Stage Progress ---
    stages = derive_stages(task_status, latest_run)

    progress_cols = st.columns(len(stages))
    for i, stage in enumerate(stages):
        with progress_cols[i]:
            icon = _stage_icon(stage.status)
            label = stage.label
            if stage.status == StageStatus.IN_PROGRESS and stage.current_step:
                label = f"{label} ({stage.current_step})"
            st.markdown(f"{icon} **{label}**")

    st.divider()

    # --- Stage Content ---
    for stage in stages:
        if stage.status == StageStatus.NOT_STARTED:
            continue

        with st.container():
            icon = _stage_icon(stage.status)
            header = f"{icon} {stage.label}"
            if stage.status == StageStatus.FAILED:
                header += " — 失败"
            elif stage.status == StageStatus.IN_PROGRESS:
                header += " — 进行中"
            st.subheader(header)

            if stage.status == StageStatus.FAILED and stage.error:
                st.error(f"错误: {stage.error}")

            renderer = _STAGE_RENDERERS.get(stage.key)
            if renderer:
                if stage.key == "creation":
                    renderer(stage, task_data)
                else:
                    renderer(stage, task_id)

            st.divider()


if __name__ == "__main__":
    render()
```

- [ ] **Step 2: Manually verify the detail page loads**

Start backend and frontend:
```bash
cd D:/AI/Codex/auditFlow
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
python -m streamlit run app/web/app.py --server.port 8501 --server.headless true
```

Open `http://localhost:8501`, navigate to 任务列表, click 查看详情 on a task.
Expected: Page shows stage progress bar and stage content sections, no fixed tabs.

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/web/pages/detail.py && git commit -m "feat: replace detail page tabs with stage-based execution flow"
```

---

### Task 4: Frontend — Add Task Files List Endpoint

**Files:**
- Modify: `app/routers/files.py`
- Modify: `app/services/file.py`
- Modify: `tests/test_files.py`

The detail page's `_render_upload` needs a file-list endpoint. Currently there is `get_task_files` in the service but no corresponding `GET /tasks/{task_id}/files` route (only upload and download exist).

- [ ] **Step 1: Write the failing test**

Add to `tests/test_files.py`:

```python
@pytest.mark.asyncio
async def test_list_task_files(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"}, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("v.pdf", io.BytesIO(b"v"), "application/pdf")),
            ("attachments", ("a.pdf", io.BytesIO(b"a"), "application/pdf")),
        ],
        headers=auth_headers,
    )

    list_resp = await client.get(f"/api/v1/tasks/{task_id}/files", headers=auth_headers)
    assert list_resp.status_code == 200
    data = list_resp.json()["data"]
    assert data["total"] == 2
    assert len(data["items"]) == 2
    roles = [item["role"] for item in data["items"]]
    assert "voucher" in roles
    assert "attachment" in roles
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_files.py::test_list_task_files -v`
Expected: FAIL — 405 or 404 on `GET /tasks/{task_id}/files`

- [ ] **Step 3: Add list endpoint to router**

Add to `app/routers/files.py` before the `upload_files` endpoint:

```python
@router.get("/tasks/{task_id}/files")
async def list_task_files(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    files = await file_service.get_task_files(db, task_id)
    return ApiResponse.ok({
        "items": [
            {
                "id": f.id,
                "role": f.role,
                "file_name": f.file_name,
                "file_hash": f.file_hash,
                "mime_type": f.mime_type,
                "page_count": f.page_count,
                "created_at": f.created_at,
            }
            for f in files
        ],
        "total": len(files),
    })
```

Add import at top of `app/routers/files.py`:

```python
from app.services import task as task_service
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_files.py::test_list_task_files -v`
Expected: PASS

- [ ] **Step 5: Run all file tests for regression**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_files.py -v`
Expected: All PASS

- [ ] **Step 6: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/routers/files.py tests/test_files.py && git commit -m "feat: add GET /tasks/{task_id}/files endpoint for listing files"
```

---

### Task 5: Frontend — Update Dashboard Default Filter and Terminology

**Files:**
- Modify: `app/web/pages/dashboard.py`
- Modify: `app/web/pages/upload.py`

- [ ] **Step 1: Update dashboard default filter to include failed and cancelled**

In `app/web/pages/dashboard.py`, change the `default` parameter of `status_filter` multiselect from:

```python
default=["created", "uploaded", "processing", "preprocessing"],
```

to:

```python
default=["created", "files_uploaded", "running", "failed", "cancelled"],
```

Also update `STATUS_MAP` to include the `files_uploaded` status and fix missing statuses:

```python
STATUS_MAP = {
    "created": ("📝", "已创建"),
    "files_uploaded": ("📤", "已上传"),
    "running": ("⏳", "处理中"),
    "completed": ("✅", "已完成"),
    "needs_review": ("🔍", "待复核"),
    "failed": ("❌", "失败"),
    "cancelled": ("🚫", "已取消"),
}
```

- [ ] **Step 2: Rename "项目名称" to "任务名称" in upload page**

In `app/web/pages/upload.py`, change:

```python
project_name = st.text_input("项目名称", placeholder="例如: 2025年度审计")
```

to:

```python
project_name = st.text_input("任务名称", placeholder="例如: 2025年度审计")
```

Also change the validation message from:

```python
st.error("请至少填写项目名称和被审计单位")
```

to:

```python
st.error("请至少填写任务名称和被审计单位")
```

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/web/pages/dashboard.py app/web/pages/upload.py && git commit -m "feat: include failed tasks in default filter, rename 项目名称 to 任务名称"
```

---

## Self-Review

**1. Spec coverage:**
- Replace detail page with stage-based flow → Task 3 ✅
- Stage derivation from task status + latest run → Task 2 ✅
- New `GET /tasks/{task_id}/runs` endpoint → Task 1 ✅
- Dashboard default filter includes failed tasks → Task 5 ✅
- File list endpoint for upload stage → Task 4 ✅
- Terminology: "项目名称" → "任务名称" in UI → Task 5 ✅
- No database migration for `project_name` → Not attempted, as spec says ✅
- Failed stage shows error → Task 2 + Task 3 ✅
- Unknown step fallback → Task 2 ✅
- Empty state for stages with no results → Task 3 ✅

**2. Placeholder scan:** No TBD/TODO found. All steps contain complete code.

**3. Type consistency:** `StageInfo`, `StageStatus`, `derive_stages` are defined in Task 2 and used consistently in Task 3. `RunListItemResponse` defined in Task 1 matches the field names used in the endpoint. `_fetch` returns `dict | list | None` consistently.
