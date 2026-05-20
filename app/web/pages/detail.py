from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state
from stages import StageStatus, StageInfo, derive_stages, STAGE_ORDER


def _fetch(task_id: str, endpoint: str) -> dict | list | None:
    """Fetch data from API endpoint."""
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}{endpoint}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
    except Exception as e:
        import logging
        logging.getLogger("auditflow.web").warning("Failed to fetch %s for task %s: %s", endpoint, task_id, e)
    return None


def _status_color(status: StageStatus) -> str:
    """Return color for stage status."""
    if status == StageStatus.COMPLETED:
        return "green"
    elif status == StageStatus.IN_PROGRESS:
        return "orange"
    elif status == StageStatus.FAILED:
        return "red"
    return "gray"


def _status_icon(status: StageStatus) -> str:
    """Return icon emoji for stage status."""
    if status == StageStatus.COMPLETED:
        return "✅"
    elif status == StageStatus.IN_PROGRESS:
        return "🔄"
    elif status == StageStatus.FAILED:
        return "❌"
    return "⚪"


def _render_task_summary(task: dict, current_step: str | None) -> None:
    """Render task summary section."""
    st.subheader("任务概览")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("任务名称", task.get("project_name") or "无")
        st.metric("被审计单位", task.get("entity_name") or "无")
    with col2:
        st.metric("审计期间", task.get("period") or "无")
        st.metric("样本编号", task.get("sample_no") or "无")
    with col3:
        st.metric("任务状态", task.get("status") or "无")
        st.metric("当前步骤", current_step or "无")


def _render_progress_bar(stages: list[StageInfo]) -> None:
    """Render horizontal stage progress bar."""
    st.subheader("执行流程")
    cols = st.columns(len(stages))
    for stage, col in zip(stages, cols):
        with col:
            color = _status_color(stage.status)
            icon = _status_icon(stage.status)
            label = stage.label
            st.markdown(
                f"""
                <div style="text-align: center; padding: 10px; border-radius: 8px; background-color: rgba(128,128,128,0.1);">
                    <span style="font-size: 28px;">{icon}</span>
                    <br/>
                    <span style="color: {color}; font-weight: bold; font-size: 12px;">{label}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_creation_stage(task: dict) -> None:
    """Render creation stage content."""
    st.markdown("#### 任务创建")
    st.write(f"**任务名称:** {task.get('project_name') or '无'}")
    st.write(f"**被审计单位:** {task.get('entity_name') or '无'}")
    st.write(f"**审计期间:** {task.get('period') or '无'}")
    st.write(f"**样本编号:** {task.get('sample_no') or '无'}")
    st.write(f"**任务 ID:** {task.get('id') or '无'}")
    st.write(f"**创建时间:** {task.get('created_at') or '无'}")


def _render_upload_stage(task_id: str) -> None:
    """Render upload stage content."""
    st.markdown("#### 文件上传")
    files_data = _fetch(task_id, "/files")
    if not files_data:
        st.info("暂无文件信息")
        return

    items = files_data.get("items", [])
    if not items:
        st.info("暂无上传文件")
        return

    # Group by role
    vouchers = [f for f in items if f.get("role") == "voucher"]
    attachments = [f for f in items if f.get("role") == "attachment"]

    col1, col2 = st.columns(2)
    with col1:
        st.metric("记账凭证", len(vouchers))
        for f in vouchers:
            st.write(f"- {f.get('file_name', '未知')}")
    with col2:
        st.metric("附件文件", len(attachments))
        with st.expander(f"查看附件列表 ({len(attachments)})"):
            for f in attachments:
                st.write(f"- {f.get('file_name', '未知')}")


def _render_recognition_stage(task_id: str) -> None:
    """Render recognition stage content."""
    st.markdown("#### AI 识别")
    di_data = _fetch(task_id, "/document-instances")
    if not di_data:
        st.info("暂无识别结果")
        return

    items = di_data.get("items", [])
    st.metric("单据实例数量", len(items))
    if items:
        st.dataframe(items, use_container_width=True, hide_index=True)


def _render_matching_stage(task_id: str) -> None:
    """Render matching stage content."""
    st.markdown("#### 匹配关系")
    match_data = _fetch(task_id, "/matches")
    if not match_data:
        st.info("暂无匹配记录")
        return

    items = match_data.get("items", [])
    st.metric("匹配记录数量", len(items))
    if items:
        st.dataframe(items, use_container_width=True, hide_index=True)


def _render_rules_stage(task_id: str) -> None:
    """Render rules stage content."""
    st.markdown("#### 规则校验")
    rules_data = _fetch(task_id, "/rule-results")
    if not rules_data:
        st.info("暂无规则结果")
        return

    items = rules_data.get("items", [])
    if not items:
        st.info("暂无规则校验结果")
        return

    STATUS_LABELS = {"pass": "通过", "warn": "警告", "fail": "失败"}
    SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}

    passes = sum(1 for r in items if r.get("status") == "pass")
    warns = sum(1 for r in items if r.get("status") == "warn")
    fails = sum(1 for r in items if r.get("status") == "fail")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("通过", passes)
    with col2:
        st.metric("警告", warns)
    with col3:
        st.metric("失败", fails)

    RULE_EMOJI = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
    for r in items:
        status_label = STATUS_LABELS.get(r.get("status"), "未知")
        severity_label = SEVERITY_LABELS.get(r.get("severity"), "未知")
        emoji = RULE_EMOJI.get(r.get("status"), "❓")
        with st.expander(f"{emoji} [{severity_label}] {r.get('rule_name', '未知')}"):
            st.write(r.get("finding", ""))


def _render_risk_stage(task_id: str) -> None:
    """Render risk stage content."""
    st.markdown("#### 风险分析")
    risk_data = _fetch(task_id, "/risk-analysis")
    if not risk_data:
        st.info("暂无风险分析结果")
        return

    RISK_LEVEL_ICONS = {"高": "🔴", "中": "🟠", "低": "🟢"}
    risk_level = risk_data.get("overall_risk_level", "未知")
    level_icon = RISK_LEVEL_ICONS.get(risk_level, "⚪")
    st.markdown(f"**整体风险等级:** {level_icon} **{risk_level}**")

    conclusion = risk_data.get("conclusion")
    if conclusion:
        st.write(conclusion)

    findings = risk_data.get("risk_findings", [])
    if findings:
        st.subheader("风险发现")
        for f in findings:
            level = f.get("risk_level", "未知")
            level_icon = RISK_LEVEL_ICONS.get(level, "⚪")
            with st.expander(f"{level_icon} {f.get('risk_type', '未知')}"):
                st.write("**描述:**", f.get("description", ""))
                evidence = f.get("evidence", [])
                if evidence:
                    st.write("**证据:**")
                    for e in evidence:
                        st.write(f"- {e}")
                st.write("**建议程序:**", f.get("suggested_audit_procedure", ""))


def _render_workpaper_stage(task_id: str) -> None:
    """Render workpaper stage content."""
    st.markdown("#### 底稿生成")
    st.write("下载审计底稿:")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("生成 Markdown 底稿", key=f"gen_md_{task_id}"):
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/markdown"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Markdown 底稿",
                        data=r.text,
                        file_name=f"工作底稿_{task_id}.md",
                        mime="text/markdown",
                        key=f"dl_md_{task_id}",
                    )
                else:
                    st.error("生成失败，请确认任务已完成处理")
            except Exception as e:
                st.error(f"请求失败: {e}")
    with col2:
        if st.button("生成 Excel 底稿", key=f"gen_xlsx_{task_id}"):
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/excel"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button(
                        "下载 Excel 底稿",
                        data=r.content,
                        file_name=f"工作底稿_{task_id}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"dl_xlsx_{task_id}",
                    )
                else:
                    st.error("生成失败，请确认任务已完成处理")
            except Exception as e:
                st.error(f"请求失败: {e}")


def _render_stage_content(task: dict, stage: StageInfo) -> None:
    """Render content for a single stage."""
    task_id = task.get("id", "")

    # Stage header with status indicator
    color = _status_color(stage.status)
    st.divider()
    st.markdown(f"### :{'green' if stage.status == StageStatus.COMPLETED else 'orange' if stage.status == StageStatus.IN_PROGRESS else 'red' if stage.status == StageStatus.FAILED else 'gray'}[{stage.label}]")

    # Handle different statuses
    if stage.status == StageStatus.FAILED:
        st.error(f"阶段失败: {stage.error or '未知错误'}")
        return

    if stage.status == StageStatus.IN_PROGRESS:
        st.info(f"正在进行: {stage.current_step or '处理中...'}")

    # Render stage-specific content
    stage_key = stage.key
    if stage_key == "creation":
        _render_creation_stage(task)
    elif stage_key == "upload":
        _render_upload_stage(task_id)
    elif stage_key == "recognition":
        _render_recognition_stage(task_id)
    elif stage_key == "matching":
        _render_matching_stage(task_id)
    elif stage_key == "rules":
        _render_rules_stage(task_id)
    elif stage_key == "risk":
        _render_risk_stage(task_id)
    elif stage_key == "workpaper":
        _render_workpaper_stage(task_id)


def render() -> None:
    """Main render function for task detail page."""
    init_session_state()
    st.title("任务详情（归档追溯）")

    task_id = st.text_input(
        "任务 ID",
        value=st.session_state.get("selected_task", ""),
        placeholder="输入任务 ID",
    )
    if not task_id:
        st.info("输入任务 ID 或从任务列表页面跳转")
        st.stop()

    # Fetch task data
    task = _fetch(task_id, "")
    if not task:
        st.error("无法获取任务信息")
        st.stop()

    # Fetch runs list
    runs_data = _fetch(task_id, "/runs")
    latest_run = None
    current_step = None
    if runs_data:
        items = runs_data.get("items", [])
        if items:
            latest_run = items[0]
            current_step = latest_run.get("current_step")

    # Derive stages
    stages = derive_stages(task.get("status", ""), latest_run)

    # Render sections
    _render_task_summary(task, current_step)
    st.divider()
    _render_progress_bar(stages)

    # Render stage content for non-NOT_STARTED stages
    for stage in stages:
        if stage.status != StageStatus.NOT_STARTED:
            _render_stage_content(task, stage)


if __name__ == "__main__":
    render()
