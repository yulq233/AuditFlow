import io

import pytest


async def _create_task_and_upload(client, auth_headers) -> str:
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"v"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"a"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    return task_id


@pytest.mark.asyncio
async def test_create_run(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp = await client.post(f"/api/v1/tasks/{task_id}/runs", json={
        "run_mode": "full",
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["task_id"] == task_id
    assert "run_id" in data
    assert data["status"] == "queued"


@pytest.mark.asyncio
async def test_get_run_status(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    create_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"},
        headers=auth_headers,
    )
    run_id = create_resp.json()["data"]["run_id"]

    resp = await client.get(
        f"/api/v1/tasks/{task_id}/runs/{run_id}", headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["run_id"] == run_id
    assert data["status"] in ("queued", "preprocessing", "extracting")


@pytest.mark.asyncio
async def test_cancel_run(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    create_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"},
        headers=auth_headers,
    )
    run_id = create_resp.json()["data"]["run_id"]

    cancel_resp = await client.post(
        f"/api/v1/tasks/{task_id}/runs/{run_id}/cancel", headers=auth_headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["data"]["status"] == "cancelled"


@pytest.mark.asyncio
async def test_run_status_requires_task_ownership(client, auth_headers):
    task1 = await _create_task_and_upload(client, auth_headers)
    task2 = await _create_task_and_upload(client, auth_headers)

    create_resp = await client.post(
        f"/api/v1/tasks/{task1}/runs", json={"run_mode": "full"},
        headers=auth_headers,
    )
    run_id = create_resp.json()["data"]["run_id"]

    resp = await client.get(
        f"/api/v1/tasks/{task2}/runs/{run_id}", headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_run_not_found(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp = await client.get(
        f"/api/v1/tasks/{task_id}/runs/nonexistent", headers=auth_headers,
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RUN_NOT_FOUND"


@pytest.mark.asyncio
async def test_create_run_task_not_found(client, auth_headers):
    resp = await client.post("/api/v1/tasks/nonexistent/runs", json={
        "run_mode": "full",
    }, headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_task_runs(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)

    resp = await client.get(f"/api/v1/tasks/{task_id}/runs", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data
    assert len(data["items"]) >= 1
    item = data["items"][0]
    assert item["task_id"] == task_id
    assert "run_id" in item
    assert "status" in item
    assert "progress" in item
    assert "current_step" in item


@pytest.mark.asyncio
async def test_list_task_runs_not_found(client, auth_headers):
    resp = await client.get("/api/v1/tasks/nonexistent/runs", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_task_runs_ordered_by_newest(client, auth_headers):
    task_id = await _create_task_and_upload(client, auth_headers)

    resp1 = await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)
    run_id_1 = resp1.json()["data"]["run_id"]

    # Cancel first run so a second can be created
    await client.post(f"/api/v1/tasks/{task_id}/runs/{run_id_1}/cancel", headers=auth_headers)

    resp2 = await client.post(f"/api/v1/tasks/{task_id}/runs", json={"run_mode": "full"}, headers=auth_headers)
    run_id_2 = resp2.json()["data"]["run_id"]

    list_resp = await client.get(f"/api/v1/tasks/{task_id}/runs", headers=auth_headers)
    items = list_resp.json()["data"]["items"]
    assert items[0]["run_id"] == run_id_2
    assert items[1]["run_id"] == run_id_1
