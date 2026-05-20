import io

import pytest


@pytest.mark.asyncio
async def test_upload_files(client, auth_headers):
    # Create task first
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test", "sample_no": "S-001",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    # Upload voucher + attachment
    voucher_content = b"voucher pdf content"
    attachment_content = b"invoice pdf content"

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(voucher_content), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(attachment_content), "application/pdf")),
        ],
        data={"file_metadata": '{"uploader":"auditor_a"}'},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "files_uploaded"
    assert len(data["voucher_files"]) == 1
    assert data["voucher_files"][0]["file_name"] == "voucher.pdf"
    assert len(data["attachment_files"]) == 1
    assert data["attachment_files"][0]["file_name"] == "invoice.pdf"


@pytest.mark.asyncio
async def test_upload_missing_voucher(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("attachments", ("invoice.pdf", io.BytesIO(b"content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VOUCHER_FILE_MISSING"


@pytest.mark.asyncio
async def test_upload_missing_attachments(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "ATTACHMENT_FILE_MISSING"


@pytest.mark.asyncio
async def test_download_file(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    upload_resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"voucher content"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"attachment content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    file_id = upload_resp.json()["data"]["voucher_files"][0]["file_id"]

    download_resp = await client.get(
        f"/api/v1/tasks/{task_id}/files/{file_id}/download",
        headers=auth_headers,
    )
    assert download_resp.status_code == 200
    assert download_resp.content == b"voucher content"


@pytest.mark.asyncio
async def test_download_file_requires_task_ownership(client, auth_headers):
    resp1 = await client.post("/api/v1/tasks", json={"project_name": "task1"}, headers=auth_headers)
    task1 = resp1.json()["data"]["task_id"]
    resp2 = await client.post("/api/v1/tasks", json={"project_name": "task2"}, headers=auth_headers)
    task2 = resp2.json()["data"]["task_id"]

    upload_resp = await client.post(
        f"/api/v1/tasks/{task1}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"voucher content"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"attachment content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    file_id = upload_resp.json()["data"]["voucher_files"][0]["file_id"]

    download_resp = await client.get(
        f"/api/v1/tasks/{task2}/files/{file_id}/download",
        headers=auth_headers,
    )
    assert download_resp.status_code == 404


@pytest.mark.asyncio
async def test_upload_sanitizes_file_name(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"}, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("../voucher.pdf", io.BytesIO(b"voucher content"), "application/pdf")),
            ("attachments", ("..\\invoice.pdf", io.BytesIO(b"attachment content"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["voucher_files"]) == 1
    assert data["voucher_files"][0]["file_name"] == "voucher.pdf"
    assert data["attachment_files"][0]["file_name"] == "invoice.pdf"


@pytest.mark.asyncio
async def test_upload_invalid_metadata_returns_400(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"}, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"voucher content"), "application/pdf")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"attachment content"), "application/pdf")),
        ],
        data={"file_metadata": "{bad-json"},
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_JSON"


@pytest.mark.asyncio
async def test_attachment_too_large(client, auth_headers, monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings, "max_attachment_size_mb", 1)

    resp = await client.post("/api/v1/tasks", json={
        "project_name": "test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    big_content = b"x" * (2 * 1024 * 1024)  # 2MB

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.pdf", io.BytesIO(b"ok"), "application/pdf")),
            ("attachments", ("big.pdf", io.BytesIO(big_content), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "ATTACHMENT_FILE_TOO_LARGE"


@pytest.mark.asyncio
async def test_list_task_files(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={"project_name": "test"}, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("v.pdf", io.BytesIO(b"v"), "application/pdf")),
            ("attachments", ("a.pdf", io.BytesIO(b"a"), "application/pdf")),
        ],
        headers=auth_headers,
    )

    list_resp = await client.get(f"/api/v1/tasks/{task_id}/files", headers=auth_headers)
    assert list_resp.status_code == 200
    data = list_resp.json()["data"]
    assert data["total"] == 2
    assert len(data["items"]) == 2
    roles = [item["role"] for item in data["items"]]
    assert "voucher" in roles
    assert "attachment" in roles


@pytest.mark.asyncio
async def test_upload_multiple_voucher_files(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "multi voucher test", "entity_name": "测试公司",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("vouchers", ("voucher-1.png", io.BytesIO(b"v1"), "image/png")),
            ("vouchers", ("voucher-2.png", io.BytesIO(b"v2"), "image/png")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"a1"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "files_uploaded"
    assert len(data["voucher_files"]) == 2
    assert data["voucher_files"][0]["file_name"] == "voucher-1.png"
    assert data["voucher_files"][1]["file_name"] == "voucher-2.png"
    assert len(data["attachment_files"]) == 1


@pytest.mark.asyncio
async def test_upload_legacy_single_voucher_field_still_works(client, auth_headers):
    resp = await client.post("/api/v1/tasks", json={
        "project_name": "legacy voucher test",
    }, headers=auth_headers)
    task_id = resp.json()["data"]["task_id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files=[
            ("voucher", ("voucher.csv", io.BytesIO(b"no,date,amount"), "text/csv")),
            ("attachments", ("invoice.pdf", io.BytesIO(b"a1"), "application/pdf")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["voucher_files"]) == 1
