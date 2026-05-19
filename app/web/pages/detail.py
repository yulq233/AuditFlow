from __future__ import annotations

import json

import httpx
import streamlit as st

from app.web.app import api_headers, api_url

st.title("任务详情")

# --- Task selector ---
task_id = st.text_input("任务 ID", value=st.session_state.get("selected_task", ""), placeholder="输入任务 ID")
if not task_id:
    st.info("输入任务 ID 或从任务列表页面跳转")
    st.stop()


def _fetch(endpoint: str) -> dict | list | None:
    try:
        r = httpx.get(api_url(f"/tasks/{task_id}{endpoint}"), headers=api_headers(), timeout=10)
        if r.is_success:
            return r.json().get("data")
        st.error(f"请求 {endpoint} 失败: {r.status_code}")
    except Exception as e:
        st.error(f"请求失败: {e}")
    return None


# --- Tabs ---
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "基本信息", "单据实例", "匹配关系", "规则校验", "风险分析",
])

with tab1:
    result = _fetch("/result")
    if result:
        st.json(result)

with tab2:
    di_data = _fetch("/document-instances")
    if di_data:
        items = di_data.get("items", [])
        st.write(f"共 {len(items)} 个单据实例")
        if items:
            st.dataframe(items, use_container_width=True)

with tab3:
    match_data = _fetch("/matches")
    if match_data:
        items = match_data.get("items", [])
        st.write(f"共 {len(items)} 条匹配记录")
        if items:
            st.dataframe(items, use_container_width=True)

with tab4:
    rules_data = _fetch("/rule-results")
    if rules_data:
        items = rules_data.get("items", [])
        st.write(f"共 {len(items)} 条规则结果")
        for r in items:
            emoji = "✅" if r.get("status") == "pass" else ("⚠️" if r.get("status") == "warn" else "❌")
            with st.expander(f"{emoji} [{r.get('severity', 'N/A')}] {r.get('rule_name', 'N/A')}"):
                st.write(r.get("finding", ""))

with tab5:
    risk_data = _fetch("/risk-analysis")
    if risk_data:
        risk_level = risk_data.get("overall_risk_level", "N/A")
        level_color = "red" if risk_level == "高" else ("orange" if risk_level == "中" else "green")
        st.markdown(f"### 整体风险等级: :{level_color}[{risk_level}]")
        st.write(risk_data.get("conclusion", ""))
        st.subheader("风险发现")
        for f in risk_data.get("risk_findings", []):
            with st.expander(f"[{f.get('risk_level', 'N/A')}] {f.get('risk_type', 'N/A')}"):
                st.write("**描述:**", f.get("description", ""))
                st.write("**证据:**", f.get("evidence", []))
                st.write("**建议程序:**", f.get("suggested_audit_procedure", ""))

# --- Evidence ---
st.divider()
st.subheader("字段级证据链")
if st.button("加载证据链"):
    evidence = _fetch("/field-evidence?confidence_lt=1.0")
    if evidence:
        items = evidence.get("items", [])
        st.write(f"共 {len(items)} 条证据")
        if items:
            st.dataframe(items, use_container_width=True)
