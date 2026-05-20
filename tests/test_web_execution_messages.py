from app.web.execution_messages import build_execution_messages, stage_from_run


def test_stage_from_run_maps_known_steps():
    assert stage_from_run({"current_step": "凭证识别", "progress": 20}) == "AI 识别"
    assert stage_from_run({"current_step": "附件分类和识别 (1/3)", "progress": 35}) == "AI 识别"
    assert stage_from_run({"current_step": "凭证与单据匹配", "progress": 70}) == "匹配关系"
    assert stage_from_run({"current_step": "规则校验", "progress": 80}) == "规则校验"
    assert stage_from_run({"current_step": "AI风险分析", "progress": 90}) == "风险分析"
    assert stage_from_run({"current_step": "底稿生成", "progress": 95}) == "底稿生成"
    assert stage_from_run(None) == "任务创建"


def test_build_messages_running_task():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "running"},
        files={"voucher_count": 2, "attachment_count": 3},
        latest_run={"run_id": "r1", "status": "running", "current_step": "规则校验", "progress": 80},
        stats={},
        outputs={},
    )
    assert messages[0]["type"] == "user_request"
    assert "2 个凭证文件、3 个附件文件" in messages[0]["content"]
    assert any(m["type"] == "system_status" and "规则校验" in m["content"] for m in messages)


def test_build_messages_completed_task_with_download():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "completed"},
        files={"voucher_count": 1, "attachment_count": 1},
        latest_run={"run_id": "r1", "status": "completed", "current_step": "完成", "progress": 100},
        stats={"risk_level": "中"},
        outputs={"pdf_ready": True, "word_ready": True},
    )
    assert any(m["type"] == "download_ready" for m in messages)
    assert any("PDF、Word" in m["content"] for m in messages)


def test_build_messages_failed_task_shows_error():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "failed"},
        files={"voucher_count": 1, "attachment_count": 1},
        latest_run={"run_id": "r1", "status": "failed", "current_step": "附件识别", "progress": 30, "error": "AI 服务错误"},
        stats={},
        outputs={},
    )
    assert any(m["type"] == "error" and "附件识别" in m["content"] for m in messages)
    assert any("AI 服务错误" in m["content"] for m in messages)


def test_build_messages_needs_review():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "needs_review"},
        files={"voucher_count": 1, "attachment_count": 2},
        latest_run={"run_id": "r1", "status": "completed", "current_step": "完成", "progress": 100},
        stats={"review_required": 3},
        outputs={},
    )
    assert any(m["type"] == "review_required" and "3 项" in m["content"] for m in messages)


def test_build_messages_with_all_stage_stats():
    messages = build_execution_messages(
        task={"task_id": "t1", "status": "running"},
        files={"voucher_count": 1, "attachment_count": 2},
        latest_run={"status": "running", "current_step": "AI风险分析", "progress": 90},
        stats={
            "voucher_instances": 1, "voucher_lines": 4,
            "document_instances": 6,
            "match_count": 4, "review_required": 2,
            "rule_pass": 5, "rule_warn": 1, "rule_fail": 1,
            "risk_level": "中",
        },
        outputs={},
    )
    contents = "\n".join(m["content"] for m in messages)
    assert "已识别 1 张凭证" in contents
    assert "4 条凭证分录" in contents
    assert "6 个附件单据实例" in contents
    assert "4 条匹配关系" in contents
    assert "5 条通过" in contents
    assert "1 条警告" in contents
    assert "1 条失败" in contents
    assert "风险等级：中" in contents
