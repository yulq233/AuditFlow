from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_generate_docx_and_pdf_workpapers(client, auth_headers):
    resp = await client.post(
        "/api/v1/tasks",
        json={"project_name": "format test", "entity_name": "测试公司"},
        headers=auth_headers,
    )
    task_id = resp.json()["data"]["task_id"]

    docx_resp = await client.get(f"/api/v1/tasks/{task_id}/workpapers/word", headers=auth_headers)
    pdf_resp = await client.get(f"/api/v1/tasks/{task_id}/workpapers/pdf", headers=auth_headers)

    assert docx_resp.status_code == 200
    assert docx_resp.content[:2] == b"PK"
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")
