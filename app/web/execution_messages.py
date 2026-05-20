from __future__ import annotations


def stage_from_run(run: dict | None) -> str:
    if run is None:
        return "任务创建"

    step = run.get("current_step", "") or ""
    progress = run.get("progress", 0) or 0

    for keyword, stage in [
        ("凭证识别", "AI 识别"),
        ("附件识别", "AI 识别"),
        ("附件分类", "AI 识别"),
        ("文件预处理", "AI 识别"),
        ("等待", "AI 识别"),
        ("匹配", "匹配关系"),
        ("规则", "规则校验"),
        ("风险", "风险分析"),
    ]:
        if keyword in step:
            return stage

    if "底稿" in step or step == "完成":
        return "底稿生成"

    if progress >= 90:
        return "底稿生成"
    if progress >= 80:
        return "风险分析"
    if progress >= 70:
        return "规则校验"
    if progress >= 60:
        return "匹配关系"
    if progress >= 10:
        return "AI 识别"
    return "文件上传"


def build_execution_messages(
    *,
    task: dict,
    files: dict,
    latest_run: dict | None,
    stats: dict,
    outputs: dict,
) -> list[dict]:
    messages: list[dict] = []
    vc = files.get("voucher_count", 0)
    ac = files.get("attachment_count", 0)
    tid = task.get("task_id") or task.get("id")

    # 1. user_request
    messages.append({
        "type": "user_request",
        "content": f"创建抽凭任务，上传 {vc} 个凭证文件、{ac} 个附件文件。",
        "stage": "任务创建",
    })

    # 2. task created
    messages.append({
        "type": "stage_result",
        "content": f"任务已创建，任务编号 {tid}。",
        "stage": "任务创建",
    })

    # 3. files received
    if vc > 0 or ac > 0:
        messages.append({
            "type": "stage_result",
            "content": f"已接收 {vc} 个凭证文件、{ac} 个附件文件。",
            "stage": "文件上传",
        })
    else:
        messages.append({
            "type": "warning",
            "content": "未上传任何文件。",
            "stage": "文件上传",
        })

    # 4. voucher recognition
    vi = stats.get("voucher_instances")
    vl = stats.get("voucher_lines")
    if vi is not None or vl is not None:
        messages.append({
            "type": "stage_result",
            "content": f"已识别 {vi or 0} 张凭证、{vl or 0} 条凭证分录。",
            "stage": "AI 识别",
        })

    # 5. document instances
    di = stats.get("document_instances")
    if di is not None:
        messages.append({
            "type": "stage_result",
            "content": f"已拆分 {di} 个附件单据实例。",
            "stage": "AI 识别",
        })

    # 6. match results
    mc = stats.get("match_count")
    if mc is not None:
        rr = stats.get("review_required", 0)
        messages.append({
            "type": "stage_result",
            "content": f"已生成 {mc} 条匹配关系，{rr} 条需要复核。",
            "stage": "匹配关系",
        })

    # 7. rule results
    rp = stats.get("rule_pass")
    if rp is not None:
        rw = stats.get("rule_warn", 0)
        rf = stats.get("rule_fail", 0)
        messages.append({
            "type": "stage_result",
            "content": f"规则校验完成：{rp} 条通过、{rw} 条警告、{rf} 条失败。",
            "stage": "规则校验",
        })

    # 8. risk level
    rl = stats.get("risk_level")
    if rl is not None:
        messages.append({
            "type": "stage_result",
            "content": f"风险等级：{rl}。",
            "stage": "风险分析",
        })

    # 9. system_status (in-progress indicator)
    if latest_run and latest_run.get("status") in ("queued", "running", "preprocessing"):
        step = latest_run.get("current_step", "")
        stage = stage_from_run(latest_run)
        messages.append({
            "type": "system_status",
            "content": f"正在执行：{step}",
            "stage": stage,
        })

    # 10. review_required
    task_status = task.get("status", "")
    review_count = stats.get("review_required", 0)
    if task_status == "needs_review" or review_count > 0:
        count = review_count if review_count > 0 else 0
        messages.append({
            "type": "review_required",
            "content": f"需要人工复核 {count} 项。",
            "stage": "复核判断",
        })

    # 11. error
    if latest_run and latest_run.get("status") == "failed":
        step = latest_run.get("current_step", "")
        error = latest_run.get("error", "未知错误")
        stage = stage_from_run(latest_run)
        messages.append({
            "type": "error",
            "content": f"{step}失败。原因：{error}",
            "stage": stage,
        })

    # 12. download_ready
    if outputs.get("md_ready") or outputs.get("excel_ready"):
        messages.append({
            "type": "download_ready",
            "content": "底稿已生成。可下载：Markdown、Excel",
            "stage": "底稿生成",
        })

    return messages
