from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from execution_messages import build_execution_messages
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


def _upload_files(task_id: str, vouchers, attachments) -> bool:
    try:
        all_files: list = []
        for v in vouchers:
            all_files.append(("vouchers", (v.name, v.getvalue(), v.type or "application/octet-stream")))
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
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/vouchers"), headers=api_headers(), timeout=10)
        if r.is_success:
            items = (r.json().get("data") or {}).get("items") or []
            stats["voucher_instances"] = len(items)
            stats["voucher_lines"] = sum(len(item.get("lines") or []) for item in items)
    except Exception:
        pass
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/document-instances"), headers=api_headers(), timeout=10)
        if r.is_success:
            stats["document_instances"] = len((r.json().get("data") or {}).get("items") or [])
    except Exception:
        pass
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/matches"), headers=api_headers(), timeout=10)
        if r.is_success:
            stats["match_count"] = len((r.json().get("data") or {}).get("items") or [])
    except Exception:
        pass
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/rule-results"), headers=api_headers(), timeout=10)
        if r.is_success:
            items = (r.json().get("data") or {}).get("items") or []
            stats["rule_pass"] = sum(1 for item in items if item.get("status") == "pass")
            stats["rule_warn"] = sum(1 for item in items if item.get("status") == "warn")
            stats["rule_fail"] = sum(1 for item in items if item.get("status") == "fail")
    except Exception:
        pass
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/risk-analysis"), headers=api_headers(), timeout=10)
        if r.is_success:
            stats["risk_level"] = (r.json().get("data") or {}).get("overall_risk_level")
    except Exception:
        pass
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/review-items"), headers=api_headers(), timeout=10)
        if r.is_success:
            stats["review_required"] = len((r.json().get("data") or {}).get("items") or [])
    except Exception:
        pass
    return stats


def _get_outputs(task_id: str) -> dict:
    outputs: dict = {}
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/pdf"), headers=api_headers(), timeout=5)
        outputs["pdf_ready"] = r.is_success
    except Exception:
        outputs["pdf_ready"] = False
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/word"), headers={"Authorization": api_headers()["Authorization"]}, timeout=5)
        outputs["word_ready"] = r.is_success
    except Exception:
        outputs["word_ready"] = False
    return outputs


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

    task_status = task.get("status", "")

    if task_status in ("completed", "needs_review"):
        col1, col2, col3 = st.columns(3)
        with col1:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/pdf"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 PDF",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.pdf",
                        mime="application/pdf",
                        key=f"exec_dl_pdf_{task_id}",
                    )
            except Exception:
                st.caption("PDF 底稿暂不可用")
        with col2:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/word"), headers={"Authorization": api_headers()["Authorization"]}, timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Word",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"exec_dl_docx_{task_id}",
                    )
            except Exception:
                st.caption("Word 底稿暂不可用")
        with col3:
            if st.button("查看详情", key=f"exec_detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")

    if task_status == "needs_review":
        if st.button("进入人工复核", key=f"exec_review_{task_id}"):
            st.switch_page("pages/review.py")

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

    if latest_run and latest_run.get("status") in ("queued", "running", "preprocessing"):
        if st.button("刷新进度", key=f"exec_refresh_{task_id}"):
            st.rerun()
        st.caption("💡 点击「刷新进度」更新执行状态")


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
        voucher_files = st.file_uploader(
            "凭证文件（可多选）",
            type=["pdf", "png", "jpg", "jpeg", "webp", "xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key="vouchers",
        )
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

            if voucher_files or attachment_files:
                with st.spinner("上传文件..."):
                    ok = _upload_files(task_id, voucher_files, attachment_files)
                if not ok:
                    st.warning("文件上传失败，可稍后重新上传")
                    st.stop()

            with st.spinner("启动处理..."):
                _start_run(task_id)

    exec_task_id = st.session_state.get("current_execution_task_id")
    if exec_task_id:
        st.divider()
        st.subheader("任务执行输出流")
        _render_execution_stream(exec_task_id)


if __name__ == "__main__":
    render()
