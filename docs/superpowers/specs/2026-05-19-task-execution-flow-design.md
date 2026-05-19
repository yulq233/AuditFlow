# Task Execution Flow Page Design

## Goal

Replace the current task detail page with a single-task execution flow page. The page should show where the task is in the business process and only reveal result content after the corresponding stage has started or completed.

This addresses two product issues:

- Failed tasks can be hidden by the current task-list filter, which makes users think no progress happened.
- The current detail page always shows "matches", "rule checks", and "risk analysis" tabs, which suggests every stage contains those result types even when the task is only created.

## Terminology

Use "task name" in the UI instead of "project name".

The existing backend field can remain `project_name` for now to avoid a database migration. Frontend labels and user-facing text should say "任务名称". A future multi-task audit project model should introduce a separate project concept instead of overloading this field.

## Scope

In scope:

- Replace the existing Streamlit task detail page with a stage-based execution flow page.
- Update task-list defaults so failed tasks are visible.
- Add backend support for querying a task's runs when the frontend does not know the run ID.
- Show uploaded file counts and per-stage summaries.
- Hide or mark future stages as not started.
- Surface run errors in the failed stage.

Out of scope:

- Database field rename from `project_name` to `task_name`.
- A separate audit project entity.
- Reworking the AI pipeline itself.
- Retrying failed runs automatically.

## Page Structure

The existing "任务详情" page becomes the execution flow page. It remains the page opened from "查看详情" in the task list.

The page has three main areas:

1. Task summary
   - Task name
   - Audited entity
   - Period
   - Sample number
   - Task ID
   - Task status
   - Current stage
   - Latest run progress
   - Failure summary when applicable

2. Stage progress
   - Fixed business stages:
     - Task created
     - Files uploaded
     - AI recognition
     - Matching
     - Rule checks
     - Risk analysis
     - Workpaper generation

3. Stage content sections
   - Each stage is a separate section.
   - Completed stages show summaries and optional details.
   - The active stage shows current step and progress.
   - The failed stage shows the error and failure context.
   - Future stages show "not started" and do not render result tables.

## Business Stages

### Task Created

Always completed once a task exists.

Show:

- Task name
- Audited entity
- Period
- Sample number
- Created time
- Task ID

### Files Uploaded

Show upload state and file counts.

Show:

- Voucher file count
- Attachment file count
- File names grouped by role
- Uploaded state

If there are no files, show that files have not been uploaded.

### AI Recognition

This business stage covers the current technical worker steps for voucher recognition and attachment recognition.

Show while running:

- Latest run progress
- Current step
- Number of document instances created so far, if available

Show when completed:

- Document instance count
- Document type
- Page range
- Source file

### Matching

Only show match content after the task reaches matching or a later stage.

Show:

- Match count
- Match type
- Match score
- Allocation amount

If no records exist after the stage has run, show an explicit empty state.

### Rule Checks

Only show rule content after the task reaches rule checking or a later stage.

Show:

- Rule total
- Passed count
- Warning count
- Failed count
- Expandable rule details with rule name, severity, and finding

### Risk Analysis

Only show risk content after the task reaches risk analysis or a later stage.

Show:

- Overall risk level
- Risk conclusion
- Risk findings

If risk analysis fails, show the failure reason instead of an empty conclusion.

### Workpaper Generation

Only show workpaper download actions after the task has completed or reached a state where workpapers are available.

Show:

- Markdown download entry
- Excel download entry

Before completion, show that workpapers will be generated after analysis finishes.

## State Model

Task status maps to visible stages as follows:

- `created`: only "Task Created" is completed.
- `files_uploaded`: "Task Created" and "Files Uploaded" are completed.
- `running`: latest run progress and `current_step` determine the active stage.
- `failed`: latest run `current_step` and `error` determine the failed stage; later stages are not started.
- `needs_review`: analysis stages are completed, and review is required.
- `completed`: all business stages are completed.
- `cancelled`: current or latest run is cancelled; later stages are not started.

Run `current_step` maps to business stages:

- "文件预处理", "凭证识别", "附件识别" -> AI Recognition
- "凭证与单据匹配" -> Matching
- "规则校验" -> Rule Checks
- "AI风险分析" -> Risk Analysis
- "底稿生成" -> Workpaper Generation
- "完成" -> Workpaper Generation completed

Unknown run steps should be displayed as part of the active run state, but the page should fall back to the nearest stage based on progress.

## Data Flow

The task list continues to use:

- `GET /api/v1/tasks`

The detail page loads:

- Task summary from `GET /api/v1/tasks/{task_id}` or `GET /api/v1/tasks/{task_id}/result`
- Files from the task file listing endpoint
- Latest run state from a new run-list endpoint
- Document instances from `GET /api/v1/tasks/{task_id}/document-instances` when the AI stage has started
- Matches from `GET /api/v1/tasks/{task_id}/matches` when matching has started
- Rule results from `GET /api/v1/tasks/{task_id}/rule-results` when rule checking has started
- Risk analysis from `GET /api/v1/tasks/{task_id}/risk-analysis` when risk analysis has started
- Workpaper endpoints only after completion or availability

## Backend API Addition

Add:

`GET /api/v1/tasks/{task_id}/runs`

Behavior:

- Validates the task exists.
- Returns run records for the task, newest first.
- Supports enough fields for progress UI:
  - `task_id`
  - `run_id`
  - `status`
  - `progress`
  - `current_step`
  - `started_at`
  - `finished_at`
  - `error`

This is needed because the detail page may know only `task_id`, not `run_id`.

## Error Handling

- Failed tasks remain visible in the task list by default.
- The detail page displays failure information at the failed business stage.
- Later stages show "not started" and do not load result endpoints.
- External AI errors, including 502 responses, are shown as user-readable stage errors.
- If a stage-specific endpoint fails to load, that stage shows a localized loading error without breaking the rest of the page.
- Empty results after a stage has run should use explicit empty states rather than blank tables.

## Testing

Backend tests:

- `GET /tasks/{task_id}/runs` returns newest runs first.
- The endpoint returns 404 for a missing task.
- Uploaded files update task state to `files_uploaded`.

Frontend or pure-function tests:

- Stage derivation from task status and latest run state.
- Failed run maps to the failed business stage and marks later stages not started.
- Created task does not load or render matching/rule/risk content as active results.
- Task-list default filters include failed tasks.

Regression tests:

- Existing task creation, file upload, run creation, and result endpoints continue to pass.
- Existing completed-task result display remains available through the new stage sections.
