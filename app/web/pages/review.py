from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state


def _fetch_review_items(task_id: str) -> list:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/review-items"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data", {}).get("items", [])
        st.error(f"获取复核列表失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return []


def _submit_review(task_id: str, target_type: str, target_id: str, field_path: str | None,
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


def render() -> None:
    init_session_state()
    st.title("人工复核")

    task_id = st.text_input("任务 ID", placeholder="输入需要复核的任务 ID")

    if not task_id:
        st.info("输入任务 ID 查看复核队列")
        st.stop()

    if st.button("加载复核队列"):
        st.session_state.review_items = _fetch_review_items(task_id)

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
                    task_id, target_type, target_id, field_path,
                    current_value, new_value, status,
                    reviewer_name, comment,
                )
                if ok:
                    st.success("复核意见已提交")
                    st.session_state.review_items = [i for i in items if i["target_id"] != target_id]
                    st.rerun()


if __name__ == "__main__":
    render()
