from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StageStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class StageInfo:
    key: str
    label: str
    status: StageStatus
    current_step: str | None = None
    error: str | None = None


STAGE_ORDER = [
    ("creation", "任务创建"),
    ("upload", "文件上传"),
    ("recognition", "AI 识别"),
    ("matching", "匹配关系"),
    ("rules", "规则校验"),
    ("risk", "风险分析"),
    ("workpaper", "底稿生成"),
]

_STEP_TO_STAGE: dict[str, str] = {
    "文件预处理": "recognition",
    "凭证识别": "recognition",
    "附件识别": "recognition",
    "凭证与单据匹配": "matching",
    "规则校验": "rules",
    "AI风险分析": "risk",
    "底稿生成": "workpaper",
    "完成": "workpaper",
    "等待处理": "recognition",
}

_STAGE_INDEX = {key: i for i, (key, _) in enumerate(STAGE_ORDER)}


def _step_to_stage_key(current_step: str | None) -> str | None:
    if not current_step:
        return None
    return _STEP_TO_STAGE.get(current_step)


def _infer_stage_from_progress(progress: int) -> str:
    if progress <= 60:
        return "recognition"
    if progress <= 75:
        return "matching"
    if progress <= 85:
        return "rules"
    if progress <= 95:
        return "risk"
    return "workpaper"


def derive_stages(
    task_status: str,
    latest_run: dict | None,
) -> list[StageInfo]:
    stages: list[StageInfo] = [
        StageInfo(key=key, label=label, status=StageStatus.NOT_STARTED)
        for key, label in STAGE_ORDER
    ]

    # Stage 0: 任务创建 — always completed if task exists
    stages[0].status = StageStatus.COMPLETED

    # Stage 1: 文件上传
    if task_status in ("files_uploaded", "running", "needs_review", "completed", "cancelled", "failed"):
        stages[1].status = StageStatus.COMPLETED

    if task_status == "created":
        return stages

    if task_status == "files_uploaded":
        return stages

    # From here, task has a run
    if latest_run is None:
        return stages

    run_status = latest_run.get("status", "")
    progress = latest_run.get("progress", 0)
    current_step = latest_run.get("current_step")
    error = latest_run.get("error")

    # Determine which stage the run has reached
    stage_key = _step_to_stage_key(current_step)
    if stage_key is None:
        stage_key = _infer_stage_from_progress(progress)

    active_idx = _STAGE_INDEX.get(stage_key, 2)

    if task_status == "cancelled":
        for i in range(2, active_idx):
            stages[i].status = StageStatus.COMPLETED
        stages[active_idx].status = StageStatus.NOT_STARTED
        for i in range(active_idx + 1, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status == "failed":
        for i in range(2, active_idx):
            stages[i].status = StageStatus.COMPLETED
        stages[active_idx].status = StageStatus.FAILED
        stages[active_idx].current_step = current_step
        stages[active_idx].error = error
        for i in range(active_idx + 1, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status in ("running", "preprocessing", "processing"):
        for i in range(2, active_idx):
            stages[i].status = StageStatus.COMPLETED
        stages[active_idx].status = StageStatus.IN_PROGRESS
        stages[active_idx].current_step = current_step
        for i in range(active_idx + 1, len(stages)):
            stages[i].status = StageStatus.NOT_STARTED
        return stages

    if task_status in ("needs_review", "completed"):
        for i in range(len(stages)):
            stages[i].status = StageStatus.COMPLETED
        return stages

    return stages
