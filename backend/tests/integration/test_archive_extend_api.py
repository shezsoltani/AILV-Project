from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy import select

from app.api import routes_archive_extend
from app.models.job_models import JOB_TYPE_EXTEND_QUESTIONS
from app.models.sql_models import GeneratedQuestion, Job, PromptEntry, Question


def _add_draft(db_session, request_id: UUID, *, stem: str = "Entwurfsfrage?") -> GeneratedQuestion:
    prompt = db_session.scalars(
        select(PromptEntry).where(PromptEntry.request_id == request_id)
    ).first()
    if prompt is None:
        prompt = PromptEntry(request_id=request_id, stage="IMPROVE", prompt_text="Prompt")
        db_session.add(prompt)
        db_session.flush()
    draft = GeneratedQuestion(
        request_id=request_id,
        prompt_id=prompt.id,
        stage="IMPROVE",
        type="SCQ",
        difficulty="easy",
        stem=stem,
        choices=["Richtig", "Falsch"],
        correct_index=0,
        rationale="Begründung",
    )
    db_session.add(draft)
    db_session.flush()
    return draft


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


@pytest.mark.parametrize("status", ["pending", "running"])
def test_regenerate_blocks_fresh_jobs_but_ignores_stale_jobs(
    client, db_session, test_user, finalized_archive_factory, auth_headers, monkeypatch, status,
):
    runner = AsyncMock()
    monkeypatch.setattr(routes_archive_extend, "run_questions_job", runner)
    collection = finalized_archive_factory(test_user)
    request_id = collection["request_id"]
    question_id = collection["question_ids"][0]
    headers = auth_headers(test_user)
    existing = Job(
        user_id=test_user.id, job_type=JOB_TYPE_EXTEND_QUESTIONS, status=status,
        request_data={"existing_request_id": str(request_id)},
    )
    db_session.add(existing)
    db_session.flush()
    existing_id = existing.id
    db_session.commit()

    blocked = client.post(f"/api/archive/questions/{question_id}/regenerate", headers=headers)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["job_id"] == str(existing_id)
    runner.assert_not_awaited()

    existing.updated_at = datetime.now(timezone.utc) - timedelta(minutes=16)
    db_session.flush()
    accepted = client.post(f"/api/archive/questions/{question_id}/regenerate", headers=headers)
    assert accepted.status_code == 202, accepted.text
    job = db_session.get(Job, UUID(accepted.json()["job_id"]))
    assert job.id != existing_id
    assert job.request_data["target_question_id"] == str(question_id)
    runner.assert_awaited_once()


def test_other_user_cannot_access_or_modify_collection_drafts_or_questions(
    client, db_session, two_users, finalized_archive_factory, monkeypatch,
):
    runner = AsyncMock()
    monkeypatch.setattr(routes_archive_extend, "run_questions_job", runner)
    owner, intruder = two_users
    collection = finalized_archive_factory(owner["user"], question_count=1)
    request_id = collection["request_id"]
    question_id = collection["question_ids"][0]
    draft = _add_draft(db_session, request_id, stem="Geheimer Entwurf?")
    draft_id = draft.id
    original_stem = db_session.get(Question, question_id).stem
    db_session.commit()

    intruder_headers = intruder["headers"]

    assert client.get(
        f"/api/archive/{request_id}/generate-more/parameters", headers=intruder_headers,
    ).status_code == 403
    assert client.post(
        f"/api/archive/{request_id}/generate-more", headers=intruder_headers, json={"count": 2},
    ).status_code == 403
    assert client.get(
        f"/api/archive/{request_id}/drafts", headers=intruder_headers,
    ).status_code == 403
    assert client.post(
        f"/api/archive/{request_id}/drafts/accept",
        headers=intruder_headers,
        json={"generated_question_ids": [str(draft_id)], "changes": [], "course_ids": []},
    ).status_code == 403
    assert client.post(
        f"/api/archive/{request_id}/drafts/discard",
        headers=intruder_headers,
        json={"generated_question_ids": [str(draft_id)]},
    ).status_code == 403
    assert client.post(
        f"/api/archive/questions/{question_id}/regenerate", headers=intruder_headers,
    ).status_code == 403
    assert client.post(
        f"/api/archive/questions/{question_id}/replace",
        headers=intruder_headers,
        json={"generated_question_id": str(draft_id)},
    ).status_code == 403

    runner.assert_not_awaited()

    # Abgelehnte Zugriffe verändern keine Daten.
    db_session.expire_all()
    questions = db_session.scalars(select(Question).where(Question.request_id == request_id)).all()
    assert len(questions) == 1
    assert questions[0].stem == original_stem
    drafts = db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all()
    assert [d.id for d in drafts] == [draft_id]
    assert db_session.scalars(select(Job)).all() == []


def test_double_accept_does_not_create_duplicate_questions(
    client, db_session, two_users, finalized_archive_factory,
):
    owner, _ = two_users
    collection = finalized_archive_factory(owner["user"], question_count=1)
    request_id = collection["request_id"]
    draft = _add_draft(db_session, request_id, stem="Einmaliger Entwurf?")
    draft_id = draft.id
    db_session.commit()

    payload = {"generated_question_ids": [str(draft_id)], "changes": [], "course_ids": []}
    first = client.post(f"/api/archive/{request_id}/drafts/accept", headers=owner["headers"], json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["accepted_count"] == 1

    second = client.post(f"/api/archive/{request_id}/drafts/accept", headers=owner["headers"], json=payload)
    assert second.status_code == 409

    db_session.expire_all()
    questions = db_session.scalars(select(Question).where(Question.request_id == request_id)).all()
    assert len(questions) == 2
    assert [q.stem for q in questions].count("Einmaliger Entwurf?") == 1


def test_replace_keeps_question_count_and_add_alternative_increases_by_one(
    client, db_session, two_users, finalized_archive_factory,
):
    owner, _ = two_users
    collection = finalized_archive_factory(owner["user"], question_count=1)
    request_id = collection["request_id"]
    question_id = collection["question_ids"][0]

    # 1. Ersetzen: Anzahl bleibt gleich (1), bestehende Frage wird aktualisiert.
    replace_draft = _add_draft(db_session, request_id, stem="Ersetzte Frage?")
    db_session.commit()

    replace_resp = client.post(
        f"/api/archive/questions/{question_id}/replace",
        headers=owner["headers"],
        json={"generated_question_id": str(replace_draft.id)},
    )
    assert replace_resp.status_code == 200, replace_resp.text
    assert replace_resp.json()["question"]["question"] == "Ersetzte Frage?"

    db_session.expire_all()
    questions_after_replace = db_session.scalars(
        select(Question).where(Question.request_id == request_id)
    ).all()
    assert len(questions_after_replace) == 1
    assert questions_after_replace[0].id == question_id
    assert questions_after_replace[0].stem == "Ersetzte Frage?"

    # 2. Zusätzliches Übernehmen einer Alternative: Anzahl steigt um 1 (auf 2).
    extra_draft = _add_draft(db_session, request_id, stem="Zusätzliche Alternative?")
    db_session.commit()

    accept_resp = client.post(
        f"/api/archive/{request_id}/drafts/accept",
        headers=owner["headers"],
        json={"generated_question_ids": [str(extra_draft.id)], "changes": [], "course_ids": []},
    )
    assert accept_resp.status_code == 200, accept_resp.text
    assert accept_resp.json()["accepted_count"] == 1

    db_session.expire_all()
    questions_after_add = db_session.scalars(
        select(Question).where(Question.request_id == request_id)
    ).all()
    assert len(questions_after_add) == 2
    assert sorted(q.stem for q in questions_after_add) == ["Ersetzte Frage?", "Zusätzliche Alternative?"]
