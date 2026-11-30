from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.api import routes_archive_extend
from app.models.job_models import JOB_TYPE_EXTEND_QUESTIONS
from app.models.sql_models import Job


@pytest.mark.parametrize("status", ["pending", "running"])
def test_generate_more_blocks_fresh_jobs_but_ignores_stale_jobs(
    client, db_session, test_user, finalized_archive_factory, auth_headers, monkeypatch, status,
):
    runner = AsyncMock()
    monkeypatch.setattr(routes_archive_extend, "run_questions_job", runner)
    collection = finalized_archive_factory(test_user)
    request_id = collection["request_id"]
    path = f"/api/archive/{request_id}/generate-more"
    headers = auth_headers(test_user)
    existing = Job(
        user_id=test_user.id, job_type=JOB_TYPE_EXTEND_QUESTIONS, status=status,
        request_data={"existing_request_id": str(request_id)},
    )
    db_session.add(existing)
    db_session.flush()
    existing_id = existing.id
    # The 409 rolls back the request session, which this test shares with its fixtures.
    # Commit the setup savepoint so that rollback leaves the test user and job in place.
    db_session.commit()

    blocked = client.post(path, headers=headers, json={"count": 3})

    assert blocked.status_code == 409
    assert blocked.json()["detail"]["job_id"] == str(existing_id)
    runner.assert_not_awaited()

    existing.updated_at = datetime.now(timezone.utc) - timedelta(minutes=16)
    db_session.flush()
    accepted = client.post(path, headers=headers, json={"count": 3})

    assert accepted.status_code == 202, accepted.text
    job = db_session.get(Job, UUID(accepted.json()["job_id"]))
    assert job.id != existing_id
    assert job.request_data["existing_request_id"] == str(request_id)
    assert job.request_data["generation_request"]["count"] == 3
    runner.assert_awaited_once()
