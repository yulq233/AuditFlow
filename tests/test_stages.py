from app.web.stages import derive_stages, StageStatus


def test_created_task_only_first_stage_done():
    stages = derive_stages(task_status="created", latest_run=None)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.NOT_STARTED
    for s in stages[2:]:
        assert s.status == StageStatus.NOT_STARTED


def test_files_uploaded_first_two_stages_done():
    stages = derive_stages(task_status="files_uploaded", latest_run=None)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.COMPLETED
    assert stages[2].status == StageStatus.NOT_STARTED


def test_running_with_ai_step():
    run = {"status": "running", "progress": 30, "current_step": "附件识别", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.COMPLETED
    assert stages[2].status == StageStatus.IN_PROGRESS
    assert stages[3].status == StageStatus.NOT_STARTED


def test_running_with_match_step():
    run = {"status": "running", "progress": 70, "current_step": "凭证与单据匹配", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[2].status == StageStatus.COMPLETED
    assert stages[3].status == StageStatus.IN_PROGRESS


def test_running_with_rules_step():
    run = {"status": "running", "progress": 80, "current_step": "规则校验", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[3].status == StageStatus.COMPLETED
    assert stages[4].status == StageStatus.IN_PROGRESS


def test_running_with_risk_step():
    run = {"status": "running", "progress": 90, "current_step": "AI风险分析", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[4].status == StageStatus.COMPLETED
    assert stages[5].status == StageStatus.IN_PROGRESS


def test_running_with_workpaper_step():
    run = {"status": "running", "progress": 95, "current_step": "底稿生成", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[5].status == StageStatus.COMPLETED
    assert stages[6].status == StageStatus.IN_PROGRESS


def test_failed_run_maps_to_failed_stage():
    run = {"status": "failed", "progress": 35, "current_step": "附件识别", "error": "AI timeout"}
    stages = derive_stages(task_status="failed", latest_run=run)
    assert stages[2].status == StageStatus.FAILED
    assert stages[2].error == "AI timeout"
    assert stages[3].status == StageStatus.NOT_STARTED


def test_completed_all_stages_done():
    run = {"status": "completed", "progress": 100, "current_step": "完成", "error": None}
    stages = derive_stages(task_status="completed", latest_run=run)
    for s in stages:
        assert s.status == StageStatus.COMPLETED


def test_cancelled_marks_current_as_not_started():
    run = {"status": "cancelled", "progress": 50, "current_step": "附件识别", "error": None}
    stages = derive_stages(task_status="cancelled", latest_run=run)
    assert stages[0].status == StageStatus.COMPLETED
    assert stages[1].status == StageStatus.COMPLETED
    assert stages[2].status == StageStatus.NOT_STARTED
    for s in stages[3:]:
        assert s.status == StageStatus.NOT_STARTED


def test_cancelled_preserves_completed_stages():
    run = {"status": "cancelled", "progress": 80, "current_step": "规则校验", "error": None}
    stages = derive_stages(task_status="cancelled", latest_run=run)
    assert stages[0].status == StageStatus.COMPLETED   # creation
    assert stages[1].status == StageStatus.COMPLETED   # upload
    assert stages[2].status == StageStatus.COMPLETED   # recognition
    assert stages[3].status == StageStatus.COMPLETED   # matching
    assert stages[4].status == StageStatus.NOT_STARTED # rules (cancelled during)
    assert stages[5].status == StageStatus.NOT_STARTED # risk
    assert stages[6].status == StageStatus.NOT_STARTED # workpaper


def test_unknown_step_falls_back_gracefully():
    run = {"status": "running", "progress": 50, "current_step": "未知步骤", "error": None}
    stages = derive_stages(task_status="running", latest_run=run)
    assert stages[2].status == StageStatus.IN_PROGRESS
    assert stages[2].current_step == "未知步骤"


def test_needs_review_all_stages_done():
    run = {"status": "completed", "progress": 100, "current_step": "完成", "error": None}
    stages = derive_stages(task_status="needs_review", latest_run=run)
    for s in stages:
        assert s.status == StageStatus.COMPLETED
