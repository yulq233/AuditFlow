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
    except Exception:
        pass
    return None


def _fetch(endpoint: str) -> dict | list | None:
    try:
        r = httpx.get(api_url(endpoint), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
    except Exception:
        pass
    return None


def _vouchers_table(task_id: str) -> None:
    """Render voucher header table after ALL vouchers recognized."""
    data = _fetch(f"/tasks/{task_id}/vouchers")
    if not data:
        st.info("凭证识别中...")
        return
    items = (data.get("items") or []) if isinstance(data, dict) else []
    if not items:
        st.info("凭证识别中...")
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
    """Render attachment info list -- incremental append, paginate after 3."""
    data = _fetch(f"/tasks/{task_id}/document-instances")
    if not data:
        st.info("附件识别中...")
        return
    items = (data.get("items") or []) if isinstance(data, dict) else []
    if not items:
        st.info("附件识别中...")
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


def _render_tracking_card(task_id: str) -> None:
    """Render execution tracking as a collapsible card."""
    run_data = _fetch(f"/tasks/{task_id}/runs")
    latest_run = None
    if run_data:
        items = (run_data.get("items") or []) if isinstance(run_data, dict) else []
        latest_run = items[0] if items else None

    task = _fetch(f"/tasks/{task_id}") or {}
    task = task if isinstance(task, dict) else {}
    task_status = task.get("status", "")
    run_status = latest_run.get("status", "") if latest_run else ""
    current_step = latest_run.get("current_step", "") if latest_run else ""

    # Stage icons
    stages = [
        ("任务创建", "✅" if task_status else "⏳"),
        ("文件上传", "✅" if task_status in ("files_uploaded", "running", "completed", "needs_review", "failed", "cancelled") else "⏳"),
        ("AI 识别", "🔄" if run_status in ("running", "preprocessing", "processing") and "识别" in (current_step or "") else "✅" if task_status in ("completed", "needs_review", "failed") else "⏳"),
        ("匹配关系", "🔄" if run_status in ("running", "preprocessing", "processing") and "匹配" in (current_step or "") else "✅" if task_status in ("completed", "needs_review") else "⏳"),
        ("规则校验", "🔄" if run_status in ("running", "preprocessing", "processing") and "规则" in (current_step or "") else "✅" if task_status in ("completed", "needs_review") else "⏳"),
        ("风险分析", "🔄" if run_status in ("running", "preprocessing", "processing") and "风险" in (current_step or "") else "✅" if task_status in ("completed", "needs_review") else "⏳"),
        ("底稿生成", "✅" if task_status in ("completed", "needs_review") else "⏳"),
    ]

    st.markdown("### 任务执行追踪")
    cols = st.columns(len(stages))
    for (label, icon), col in zip(stages, cols):
        with col:
            st.markdown(
                f"<div style='text-align:center;padding:8px;border-radius:6px;background:rgba(128,128,128,0.1);'>"
                f"<span style='font-size:24px;'>{icon}</span><br/>"
                f"<span style='font-size:11px;'>{label}</span></div>",
                unsafe_allow_html=True,
            )

    # Stage detail content
    st.divider()

    # 1. Task created
    st.write("**任务创建**")
    st.info("已开启异步抽样，可跳转至任务详情页查询详细任务进度")

    # 2. File upload
    if task_status != "created":
        st.write("**文件上传**")
        files_data = _fetch(f"/tasks/{task_id}/files")
        if files_data:
            items = (files_data.get("items") or []) if isinstance(files_data, dict) else []
            vc = sum(1 for f in items if f.get("role") == "voucher")
            ac = sum(1 for f in items if f.get("role") == "attachment")
            st.info(f"已接收 {vc} 个凭证文件、{ac} 个附件文件")

    # 3. AI Recognition
    if task_status not in ("created", "files_uploaded"):
        st.write("**AI 识别**")

        # 3a. Voucher table (only when data arrives)
        vi_data = _fetch(f"/tasks/{task_id}/vouchers")
        if vi_data:
            st.success("凭证识别完成")
            _vouchers_table(task_id)
        else:
            st.info("凭证识别中...")

        # 3b. Attachment list (incremental)
        di_data = _fetch(f"/tasks/{task_id}/document-instances")
        if di_data:
            st.success("附件识别完成")
            _attachments_list(task_id)
        else:
            st.info("附件识别中...")

    # 4. Match
    if task_status not in ("created", "files_uploaded"):
        match_data = _fetch(f"/tasks/{task_id}/matches")
        if match_data:
            st.write("**匹配关系**")
            items = (match_data.get("items") or []) if isinstance(match_data, dict) else []
            matched = sum(1 for m in items if m.get("match_type") != "unmatched")
            unmatched = sum(1 for m in items if m.get("match_type") == "unmatched")
            st.info(f"匹配成功 {matched} 条，失败 {unmatched} 条")

    # 5. Rules
    if task_status not in ("created", "files_uploaded"):
        rules_data = _fetch(f"/tasks/{task_id}/rule-results")
        if rules_data:
            st.write("**规则校验**")
            items = (rules_data.get("items") or []) if isinstance(rules_data, dict) else []
            passes = sum(1 for r in items if r.get("status") == "pass")
            warns = sum(1 for r in items if r.get("status") == "warn")
            fails = sum(1 for r in items if r.get("status") == "fail")
            st.info(f"通过 {passes} / 警告 {warns} / 失败 {fails}")

    # 6. Risk
    if task_status not in ("created", "files_uploaded"):
        risk_data = _fetch(f"/tasks/{task_id}/risk-analysis")
        if risk_data and isinstance(risk_data, dict):
            st.write("**风险分析**")
            st.info(f"风险等级: {risk_data.get('overall_risk_level','?')}")

    # 7. Download
    if task_status in ("completed", "needs_review"):
        st.write("**底稿生成**")
        col1, col2, col3 = st.columns(3)
        with col1:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/pdf"), headers=api_headers(), timeout=30)
                if r.is_success:
                    st.download_button("下载 PDF", data=r.content, file_name=f"工作底稿_{task_id}.pdf", mime="application/pdf", key=f"dl_pdf_{task_id}")
            except Exception:
                st.caption("PDF 暂不可用")
        with col2:
            try:
                r = httpx.get(api_url(f"/tasks/{task_id}/workpapers/word"), headers={"Authorization": api_headers()["Authorization"]}, timeout=30)
                if r.is_success:
                    st.download_button("下载 Word", data=r.content, file_name=f"工作底稿_{task_id}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=f"dl_word_{task_id}")
            except Exception:
                st.caption("Word 暂不可用")
        with col3:
            if st.button("查看详情", key=f"detail_{task_id}"):
                st.session_state.selected_task = task_id
                st.switch_page("pages/detail.py")

    # Error state
    if run_status == "failed":
        st.error(f"处理失败: {latest_run.get('error','未知错误')}")
        if st.button("重试", key=f"retry_{task_id}"):
            _start_run(task_id)
            st.rerun()

    # Need review
    if task_status == "needs_review":
        if st.button("进入人工复核", key=f"review_{task_id}"):
            st.switch_page("pages/review.py")


def render() -> None:
    init_session_state()
    st.title("新建抽凭任务")

    # ── Initial state: only a button ──
    if "show_form" not in st.session_state:
        st.session_state.show_form = False

    if not st.session_state.show_form:
        if st.button("新建抽凭任务", type="primary", key="new_task_btn"):
            st.session_state.show_form = True
            st.rerun()
    else:
        # ── Form state ──
        form_key = f"new_task_form_{st.session_state.get('_form_id', 0)}"
        with st.form(form_key):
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
                "附件（可多选）",
                type=["pdf", "png", "jpg", "jpeg", "xlsx", "xls", "csv"],
                accept_multiple_files=True,
                key="attachments",
            )

            st.subheader("选择校验规则")
            rule_options = {
                "balance_check": "Balance Check - 借贷平衡校验",
                "duplicate_detection": "Duplicate Detection - 重复单据检测",
                "amount_consistency": "Amount Consistency - 凭证金额与附件金额一致性",
                "attachment_count": "Attachment Count - 附件张数校验",
                "match_integrity": "Match Integrity - 凭证行匹配完整性",
                "date_reasonableness": "Date Reasonableness - 日期合理性校验",
                "field_completeness": "Field Completeness - 关键字段完整性校验",
                "amount_reasonableness": "Amount Reasonableness - 金额合理性校验",
                "counterparty_consistency": "Counterparty Consistency - 交易对手一致性校验",
                "header_completeness": "Header Completeness - 凭证头字段完整性",
            }
            all_rules = list(rule_options.keys())
            all_selected = st.checkbox("启用全部规则（记账凭证校验规则）", value=True)
            selected_rules = []
            if not all_selected:
                for rid, label in rule_options.items():
                    if st.checkbox(label, value=True, key=f"rule_sel_{rid}"):
                        selected_rules.append(rid)
            else:
                selected_rules = all_rules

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
                        "metadata": {"selected_rules": selected_rules},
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

                st.session_state.show_form = False
                st.session_state._form_id = st.session_state.get("_form_id", 0) + 1
                st.session_state._show_tracking = True
                st.rerun()

    # ── Tracking state ──
    exec_task_id = st.session_state.get("current_execution_task_id")
    if exec_task_id and st.session_state.get("_show_tracking"):
        st.divider()
        with st.expander("任务执行追踪", expanded=True):
            _render_tracking_card(exec_task_id)
            if st.button("关闭", key="close_tracking"):
                st.session_state._show_tracking = False
                st.session_state.current_execution_task_id = ""
                st.rerun()
        # Auto-polling
        st.caption("自动刷新中...")
        import time

        time.sleep(5)
        st.rerun()


if __name__ == "__main__":
    render()
