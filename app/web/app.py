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
