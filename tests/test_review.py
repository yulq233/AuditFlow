import pytest
from app.services.review import submit_review


@pytest.mark.asyncio
async def test_submit_review(db_session):
    record = await submit_review(
        db_session, "task_x", "field", "target_1",
        "amount", "5000", "50000", "reviewed", "auditor_a", "已核对",
    )
    assert record.review_status == "reviewed"
    assert record.old_value == "5000"
    assert record.new_value == "50000"
