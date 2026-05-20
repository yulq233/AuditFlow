from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state

STATUS_MAP = {
    "created": ("📝", "已创建"),
    "files_uploaded": ("📤", "已上传"),
    "running": ("⏳", "处理中"),
    "completed": ("✅", "已完成"),
    "needs_review": ("🔍", "待复核"),
    "failed": ("❌", "失败"),
    "cancelled": ("🚫", "已取消"),
}


def _fetch_tasks(page: int, page_size: int):
    try:
        r = httpx.get(api_url(f"/tasks?page={page}&page_size={page_size}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data", {})
        st.error(f"获取任务列表失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


def render() -> None:
    init_session_state()
    st.title("任务列表")

    col1, col2, col3 = st.columns([2, 1, 1])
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
    with col2:
        page_size = st.selectbox("每页条数", [10, 20, 50], index=1)
    with col3:
        st.caption("")
        if st.button("刷新"):
            st.rerun()

    data = _fetch_tasks(1, page_size) or {}

    items = data.get("items", [])
    total = data.get("total", 0)

    selected_statuses = STATUS_FILTER_OPTIONS.get(filter_label)
    if selected_statuses:
        items = [t for t in items if t.get("status", "") in selected_statuses]

    st.caption(f"显示 {len(items)} / {total} 个任务")

    for task in items:
        task_id = task["id"]
        status = task.get("status", "created")
        emoji, label = STATUS_MAP.get(status, ("❓", status))

        with st.container():
            cols = st.columns([1, 3, 2, 1, 1])
            with cols[0]:
                st.write(f"{emoji} {label}")
            with cols[1]:
                st.markdown(f"**{task.get('project_name', '无')}** / {task.get('entity_name', '无')}")
            with cols[2]:
                st.caption(f"编号: {task.get('sample_no', '无')} | 期间: {task.get('period', '无')}")
            with cols[3]:
                st.caption(task.get("created_at", "")[:16] if task.get("created_at") else "")
            with cols[4]:
                if st.button("查看详情", key=f"detail_{task_id}"):
                    st.session_state.selected_task = task_id
                    st.switch_page("pages/detail.py")
        st.divider()


if __name__ == "__main__":
    render()
