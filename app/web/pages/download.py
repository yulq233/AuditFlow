from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state


def _fetch_markdown(task_id: str) -> str | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/markdown"), headers=api_headers(), timeout=30)
        if r.is_success:
            return r.text
        st.error(f"获取 Markdown 底稿失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


def _download_excel(task_id: str) -> bytes | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/excel"), headers=api_headers(), timeout=30)
        if r.is_success:
            return r.content
        st.error(f"获取 Excel 底稿失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


def render() -> None:
    init_session_state()
    st.title("工作底稿下载")
    st.info("底稿下载已移入新建任务执行流和任务详情页。本页仅保留兼容入口。")

    task_id = st.text_input("任务 ID", placeholder="输入任务 ID 获取底稿")

    if not task_id:
        st.info("输入任务 ID 获取工作底稿")
        st.stop()

    st.subheader("Markdown 工作底稿")
    if st.button("加载 Markdown 预览"):
        md = _fetch_markdown(task_id)
        if md:
            st.session_state.md_content = md
            st.markdown(md)
        else:
            st.warning("无法加载 Markdown 底稿（可能该任务尚未完成处理）")

    if st.session_state.get("md_content"):
        st.download_button(
            "下载 Markdown 底稿",
            data=st.session_state.md_content,
            file_name=f"工作底稿_{task_id}.md",
            mime="text/markdown",
        )

    st.divider()

    st.subheader("Excel 工作底稿")
    if st.button("下载 Excel 底稿"):
        xlsx = _download_excel(task_id)
        if xlsx:
            st.download_button(
                "点击下载 Excel 底稿",
                data=xlsx,
                file_name=f"工作底稿_{task_id}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            st.warning("无法获取 Excel 底稿（可能该任务尚未完成处理）")


if __name__ == "__main__":
    render()
