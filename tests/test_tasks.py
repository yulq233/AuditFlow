import pytest


@pytest.mark.asyncio
async def test_create_task(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "2026年年审",
        "entity_name": "某某公司",
        "period": "2026-01",
        "sample_no": "AP-001",
    }, headers=auth_headers)

    assert resp.status_code == 201
    data = resp.json()
    assert data["success"] is True
    assert "task_id" in data["data"]
    assert data["data"]["status"] == "created"


@pytest.mark.asyncio
async def test_get_task(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["id"] == task_id
    assert data["project_name"] == "test"


@pytest.mark.asyncio
async def test_get_task_not_found(client, auth_headers):
    resp = await client.get("/api/v1/tasks/nonexistent", headers=auth_headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"


@pytest.mark.asyncio
async def test_list_tasks(client, auth_headers):
    await client.post("/api/v1/tasks", json={"project_name": "p1"}, headers=auth_headers)
    await client.post("/api/v1/tasks", json={"project_name": "p2"}, headers=auth_headers)

    resp = await client.get("/api/v1/tasks?page=1&page_size=10", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 2
    assert len(data["items"]) == 2


@pytest.mark.asyncio
async def test_unauthorized(client):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"
    assert resp.json()["request_id"]
    assert resp.json()["timestamp"]
