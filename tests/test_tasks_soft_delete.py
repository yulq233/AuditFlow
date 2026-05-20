from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models.task import Task


@pytest.mark.asyncio
async def test_soft_delete_model_level(db_session):
    """Soft delete sets deleted_at, and default queries with deleted_at.is_(None) exclude it."""
    task = Task(
        project_name="test-delete-model",
        entity_name="test",
        status="created",
    )
    db_session.add(task)
    await db_session.flush()

    original_id = task.id
    assert task.deleted_at is None

    # Mark as deleted
    task.deleted_at = datetime.now(timezone.utc).isoformat()
    await db_session.flush()

    # Query with soft-delete filter should NOT find it
    result = await db_session.execute(
        select(Task).where(Task.id == original_id, Task.deleted_at.is_(None))
    )
    assert result.scalar_one_or_none() is None

    # Raw query without filter still finds it (soft delete keeps the row)
    result = await db_session.execute(select(Task).where(Task.id == original_id))
    found = result.scalar_one_or_none()
    assert found is not None
    assert found.deleted_at is not None


@pytest.mark.asyncio
async def test_delete_task_api(client, auth_headers):
    """DELETE /api/v1/tasks/{task_id} soft-deletes the task."""
    # Create a task
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test-delete-api",
        "entity_name": "test-entity",
    }, headers=auth_headers)
    assert resp.status_code == 201
    task_id = resp.json()["data"]["task_id"]

    # Delete it
    resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["data"]["task_id"] == task_id
    assert data["data"]["deleted_at"] is not None


@pytest.mark.asyncio
async def test_delete_task_not_found(client, auth_headers):
    """Deleting a non-existent task returns 404."""
    resp = await client.delete("/api/v1/tasks/nonexistent-id", headers=auth_headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"


@pytest.mark.asyncio
async def test_delete_task_already_deleted(client, auth_headers):
    """Deleting an already-deleted task returns 404."""
    # Create
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "double-delete",
    }, headers=auth_headers)
    assert resp.status_code == 201
    task_id = resp.json()["data"]["task_id"]

    # First delete
    resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200

    # Second delete should fail
    resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_excludes_deleted(client, auth_headers):
    """Deleted tasks should not appear in the list endpoint."""
    # Create two tasks
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "keep-me",
    }, headers=auth_headers)
    assert resp.status_code == 201
    keep_id = resp.json()["data"]["task_id"]

    resp = await client.post("/api/v1/tasks", json={
        "project_name": "delete-me",
    }, headers=auth_headers)
    assert resp.status_code == 201
    delete_id = resp.json()["data"]["task_id"]

    # Soft-delete one
    resp = await client.delete(f"/api/v1/tasks/{delete_id}", headers=auth_headers)
    assert resp.status_code == 200

    # List should only return 1 (not the deleted one)
    resp = await client.get("/api/v1/tasks?page=1&page_size=20", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == keep_id
