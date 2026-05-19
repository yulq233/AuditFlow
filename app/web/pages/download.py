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
