from __future__ import annotations

import streamlit as st

from shared import init_session_state


def render() -> None:
    st.set_page_config(page_title="审计流程 - AI审计抽凭", layout="wide")
    init_session_state()

    with st.sidebar:
        st.title("审计流程")
        st.caption("AI 审计抽凭工具")

        st.session_state.backend_url = st.text_input(
            "后端地址", value=st.session_state.backend_url,
        )
        st.session_state.api_key = st.text_input(
            "API 密钥", value=st.session_state.api_key, type="password",
        )

        st.divider()
        st.caption("v0.1.0 | Plan D")

    pg = st.navigation([
        st.Page("pages/upload.py", title="新建任务", icon="📤"),
        st.Page("pages/dashboard.py", title="任务列表", icon="📋"),
        st.Page("pages/review.py", title="人工复核", icon="✅"),
    ])
    pg.run()


if __name__ == "__main__":
    render()
