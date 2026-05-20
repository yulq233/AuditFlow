from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state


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
        all_files: list = []
        if voucher:
            all_files.append(("voucher", (voucher.name, voucher.getvalue(), voucher.type or "application/octet-stream")))
        for a in attachments:
            all_files.append(("attachments", (a.name, a.getvalue(), a.type or "application/octet-stream")))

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
            st.success(f"任务已创建: {task_id}")

            if voucher_file or attachment_files:
                with st.spinner("上传文件..."):
                    ok = _upload_files(task_id, voucher_file, attachment_files)
                if not ok:
                    st.warning("文件上传失败，可稍后重新上传")
                    st.stop()
                st.success("文件上传完成")

            with st.spinner("启动 AI 识别处理..."):
                run_data = _start_run(task_id)
            if run_data:
                st.success(f"处理已启动 (Run: {run_data['run_id']})")
                st.info("前往「任务列表」页面查看进度")
            else:
                st.warning("处理启动失败，请前往任务列表手动启动")


if __name__ == "__main__":
    render()
