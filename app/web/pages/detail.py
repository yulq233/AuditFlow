from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

from shared import api_headers, api_url, init_session_state
from stages import StageStatus, derive_stages


def _fetch(endpoint: str) -> dict | list | None:
    """Fetch data from API (same pattern as upload.py)."""
    try:
        r = httpx.get(api_url(endpoint), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
    except Exception:
        pass
    return None


def _render_task_summary(task: dict, current_step: str | None) -> None:
    """Render task summary metrics."""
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


def _vouchers_table(task_id: str) -> None:
    """Render voucher header table (same as upload.py)."""
    data = _fetch(f"/tasks/{task_id}/vouchers")
    if not data:
        st.info("暂无凭证数据")
        return
    items = (data.get("items") or []) if isinstance(data, dict) else []
    if not items:
        st.info("暂无凭证数据")
        return
    st.markdown("**凭证基本信息列表**")
    import pandas as pd

    rows = []
    for v in items:
        rows.append({
            "凭证编号": v.get("voucher_no", ""),
            "凭证日期": v.get("voucher_date", ""),
            "借方合计": v.get("total_debit", 0),
            "贷方合计": v.get("total_credit", 0),
            "附件张数": v.get("attachments_count", 0),
            "制单人": v.get("maker", ""),
        })
    page_size = 10
    total_pages = max(1, (len(rows) + page_size - 1) // page_size)
    page_key = f"voucher_page_{task_id}"
    if page_key not in st.session_state:
        st.session_state[page_key] = 0
    page = st.session_state[page_key]
    start = page * page_size
    end = start + page_size
    df = pd.DataFrame(rows[start:end])
    st.dataframe(df, use_container_width=True, hide_index=True)
    # Pagination
    cols = st.columns([1, 1, 1, 1])
    with cols[0]:
        if st.button("上一页", key=f"v_prev_{task_id}", disabled=(page == 0)):
            st.session_state[page_key] -= 1
            st.rerun()
    with cols[1]:
        st.caption(f"第 {page+1}/{total_pages} 页")
    with cols[2]:
        if st.button("下一页", key=f"v_next_{task_id}", disabled=(page >= total_pages - 1)):
            st.session_state[page_key] += 1
            st.rerun()
    with cols[3]:
        st.caption(f"共 {len(rows)} 条")
    # Expandable voucher lines
    for v in items:
        lines = v.get("lines", [])
        if lines:
            with st.expander(f"凭证 {v.get('voucher_no','')} -- 分录明细"):
                line_df = pd.DataFrame([
                    {
                        "摘要": l.get("summary", ""),
                        "科目编码": l.get("account_code", ""),
                        "科目名称": l.get("account_name", ""),
                        "借方金额": l.get("debit_amount", 0),
                        "贷方金额": l.get("credit_amount", 0),
                        "交易对方": l.get("counterparty", ""),
                    }
                    for l in lines
                ])
                st.dataframe(line_df, use_container_width=True, hide_index=True)


def _attachments_list(task_id: str) -> None:
    """Render attachment info list (same as upload.py)."""
    data = _fetch(f"/tasks/{task_id}/document-instances")
    if not data:
        st.info("暂无附件数据")
        return
    items = (data.get("items") or []) if isinstance(data, dict) else []
    if not items:
        st.info("暂无附件数据")
        return
    # Fetch extractions for content summary
    ext_data = _fetch(f"/tasks/{task_id}/extractions")
    ext_map = {}
    if ext_data:
        ext_items = (ext_data.get("items") or []) if isinstance(ext_data, dict) else []
        for e in ext_items:
            ext_map[e.get("instance_id")] = e.get("extracted_json", "{}")

    st.markdown("**附件信息列表**")
    import json

    import pandas as pd

    rows = []
    for d in items:
        doc_type = d.get("document_type", "")
        eid = d.get("id", "")
        raw = ext_map.get(eid, "{}")
        extracted = {}
        if isinstance(raw, str):
            try:
                extracted = json.loads(raw)
            except json.JSONDecodeError:
                pass
        else:
            extracted = raw
        # Build content summary by doc type
        summary = doc_type
        if "增值税发票" in doc_type or "invoice" in doc_type.lower():
            seller_name = (
                extracted.get("seller", {}).get("name", "?")
                if isinstance(extracted.get("seller"), dict)
                else "?"
            )
            summary = f"发票号码: {extracted.get('invoice_number','?')}, 金额: {extracted.get('total_with_tax','?')}, 销售方: {seller_name}"
        elif "银行回单" in doc_type or "银行电子回单" in doc_type:
            summary = f"对方: {extracted.get('opposite_name','?')}, 金额: {extracted.get('amount','?')}, 摘要: {extracted.get('summary','?')}"
        elif "住宿费" in doc_type:
            hotel_name = (
                extracted.get("seller", {}).get("name", "?")
                if isinstance(extracted.get("seller"), dict)
                else "?"
            )
            summary = f"酒店: {hotel_name}, 金额: {extracted.get('total_with_tax','?')}"
        else:
            fallback = (
                extracted.get("total_with_tax")
                or extracted.get("amount")
                or extracted.get("summary")
                or "?"
            )
            summary = f"{doc_type} -- {fallback}"
        rows.append({
            "附件名称": d.get("file_id", ""),
            "页数": f"第{d.get('page_start','?')}-{d.get('page_end','?')}页",
            "识别内容": summary,
        })
    page_size = 3
    total_pages = max(1, (len(rows) + page_size - 1) // page_size)
    page_key = f"att_page_{task_id}"
    if page_key not in st.session_state:
        st.session_state[page_key] = 0
    page = st.session_state[page_key]
    start = page * page_size
    end = start + page_size
    df = pd.DataFrame(rows[start:end])
    st.dataframe(df, use_container_width=True, hide_index=True)
    # Pagination
    cols = st.columns([1, 1, 1, 1])
    with cols[0]:
        if st.button("上一页", key=f"a_prev_{task_id}", disabled=(page == 0)):
            st.session_state[page_key] -= 1
            st.rerun()
    with cols[1]:
        st.caption(f"第 {page+1}/{total_pages} 页")
    with cols[2]:
        if st.button("下一页", key=f"a_next_{task_id}", disabled=(page >= total_pages - 1)):
            st.session_state[page_key] += 1
            st.rerun()
    with cols[3]:
        st.caption(f"共 {len(rows)} 条")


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
    task = _fetch(f"/tasks/{task_id}")
    if not task or not isinstance(task, dict):
        st.error("无法获取任务信息")
        st.stop()

    # Fetch runs list
    runs_data = _fetch(f"/tasks/{task_id}/runs")
    latest_run = None
    current_step = None
    if runs_data:
        items = (runs_data.get("items") or []) if isinstance(runs_data, dict) else []
        if items:
            latest_run = items[0]
            current_step = latest_run.get("current_step")

    # Derive stage statuses
    stages = derive_stages(task.get("status", ""), latest_run)
    task_status = task.get("status", "")

    # ── Summary ──
    _render_task_summary(task, current_step)
    st.divider()

    # ── Stage icon row (same style as upload.py) ──
    st.markdown("### 执行流程")
    cols = st.columns(len(stages))
    for stage, col in zip(stages, cols):
        with col:
            icon = (
                "✅"
                if stage.status == StageStatus.COMPLETED
                else "❌"
                if stage.status == StageStatus.FAILED
                else "🔄"
                if stage.status == StageStatus.IN_PROGRESS
                else "⏳"
            )
            st.markdown(
                f"<div style='text-align:center;padding:8px;border-radius:6px;background:rgba(128,128,128,0.1);'>"
                f"<span style='font-size:24px;'>{icon}</span><br/>"
                f"<span style='font-size:11px;'>{stage.label}</span></div>",
                unsafe_allow_html=True,
            )

    # ── Stage content sections (unified, matching upload.py style) ──
    st.divider()

    # 1. 任务创建
    st.markdown("### 任务创建")
    st.write(f"**任务 ID:** {task.get('id') or '无'}")
    st.write(f"**创建时间:** {task.get('created_at') or '无'}")
    st.info("已开启异步抽样，可跳转至任务详情页查询详细任务进度")

    # 2. 文件上传
    if stages[1].status != StageStatus.NOT_STARTED:
        st.markdown("### 文件上传")
        files_data = _fetch(f"/tasks/{task_id}/files")
        if files_data:
            items = (files_data.get("items") or []) if isinstance(files_data, dict) else []
            vc = sum(1 for f in items if f.get("role") == "voucher")
            ac = sum(1 for f in items if f.get("role") == "attachment")
            st.info(f"已接收 {vc} 个凭证文件、{ac} 个附件文件")
            if items:
                with st.expander("文件列表"):
                    for f in items:
                        role_label = "凭证" if f.get("role") == "voucher" else "附件"
                        st.write(f"- [{role_label}] {f.get('file_name', '未知')}")

    # 3. AI 识别
    if stages[2].status != StageStatus.NOT_STARTED:
        st.markdown("### AI 识别")
        _vouchers_table(task_id)
        _attachments_list(task_id)

    # 4. 匹配关系
    if stages[3].status != StageStatus.NOT_STARTED:
        st.markdown("### 匹配关系")
        match_data = _fetch(f"/tasks/{task_id}/matches")
        if match_data:
            items = (match_data.get("items") or []) if isinstance(match_data, dict) else []
            matched = sum(1 for m in items if m.get("match_type") != "unmatched")
            unmatched = sum(1 for m in items if m.get("match_type") == "unmatched")
            st.info(f"匹配成功 {matched} 条，失败 {unmatched} 条")
            if items:
                import pandas as pd

                st.dataframe(
                    pd.DataFrame([
                        {
                            "凭证编号": m.get("voucher_no", ""),
                            "单据类型": m.get("document_type", ""),
                            "匹配类型": m.get("match_type", ""),
                            "匹配依据": m.get("match_basis", ""),
                        }
                        for m in items
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )

    # 5. 规则校验
    if stages[4].status != StageStatus.NOT_STARTED:
        st.markdown("### 规则校验")
        rules_data = _fetch(f"/tasks/{task_id}/rule-results")
        if rules_data:
            items = (rules_data.get("items") or []) if isinstance(rules_data, dict) else []
            if items:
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
                STATUS_LABELS = {"pass": "通过", "warn": "警告", "fail": "失败"}
                SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}
                RULE_EMOJI = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
                for r in items:
                    emoji = RULE_EMOJI.get(r.get("status"), "❓")
                    sev = SEVERITY_LABELS.get(r.get("severity"), "未知")
                    status_label = STATUS_LABELS.get(r.get("status"), "未知")
                    with st.expander(f"{emoji} [{sev}] {r.get('rule_name', '未知')}"):
                        st.write(r.get("finding", ""))

    # 6. 风险分析
    if stages[5].status != StageStatus.NOT_STARTED:
        st.markdown("### 风险分析")
        risk_data = _fetch(f"/tasks/{task_id}/risk-analysis")
        if risk_data and isinstance(risk_data, dict):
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

    # 7. 底稿生成 — download buttons only when completed/needs_review
    if task_status in ("completed", "needs_review"):
        st.markdown("### 底稿生成")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("生成 Markdown 底稿", key=f"gen_md_{task_id}"):
                try:
                    r = httpx.get(
                        api_url(f"/tasks/{task_id}/workpapers/markdown"),
                        headers=api_headers(),
                        timeout=30,
                    )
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
                    r = httpx.get(
                        api_url(f"/tasks/{task_id}/workpapers/excel"),
                        headers=api_headers(),
                        timeout=30,
                    )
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

    # ── Error state ──
    if latest_run and latest_run.get("status") == "failed":
        st.error(f"处理失败: {latest_run.get('error', '未知错误')}")

    # ── Needs review navigation ──
    if task_status == "needs_review":
        st.divider()
        if st.button("进入人工复核", key=f"review_{task_id}"):
            st.switch_page("pages/review.py")


if __name__ == "__main__":
    render()
