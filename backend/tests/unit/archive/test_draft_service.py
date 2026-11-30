from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.archive_models import AcceptArchiveDraftsRequest
from app.models.finalization_models import FinalQuestion
from app.services.archive import draft_service
from app.services.finalization import finalize_service


@pytest.fixture
def draft_context(monkeypatch):
    db = Mock()
    request_id, user_id = uuid4(), uuid4()
    draft = SimpleNamespace(
        id=uuid4(), request_id=request_id, prompt_id=uuid4(), stem="Alte Frage?",
        type="SCQ", difficulty="easy", choices=["A", "B"], correct_index=0,
        correct_indices=None, answer=None, rationale=None,
    )
    load = Mock(return_value=[draft])
    delete = Mock(return_value=1)
    monkeypatch.setattr(draft_service, "load_question_collection", Mock())
    monkeypatch.setattr(draft_service, "find_active_extension_job", Mock(return_value=None))
    monkeypatch.setattr(draft_service, "get_generated_questions_by_ids", load)
    monkeypatch.setattr(draft_service, "delete_generated_questions_by_ids", delete)
    return db, request_id, user_id, draft, load, delete


def test_accept_persists_edited_question_with_courses(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    add_question, add_links = Mock(), Mock()
    course_ids = [uuid4()]
    monkeypatch.setattr(finalize_service, "ensure_courses_belong_to_user", Mock(return_value=course_ids))
    monkeypatch.setattr(finalize_service, "add_final_question", add_question)
    monkeypatch.setattr(finalize_service.course_repo, "add_question_courses", add_links)
    db.flush.side_effect = lambda: setattr(add_question.call_args.args[1], "id", uuid4())
    payload = AcceptArchiveDraftsRequest(
        generated_question_ids=[draft.id], course_ids=course_ids,
        changes=[FinalQuestion(generated_question_id=draft.id, stem="Neue Frage?")],
    )

    assert draft_service.accept_archive_drafts(db, request_id, user_id, payload) == 1
    question = add_question.call_args.args[1]
    assert (question.request_id, question.prompt_id, question.stem, question.choices) == (
        request_id, draft.prompt_id, "Neue Frage?", draft.choices,
    )
    add_links.assert_called_once_with(db, [question.id], course_ids)
    delete.assert_called_once_with(db, request_id, [draft.id])
    db.commit.assert_called_once()


def test_accept_rolls_back_if_delete_fails(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    persist = Mock(return_value=[object()])
    monkeypatch.setattr(draft_service, "persist_final_questions", persist)
    delete.side_effect = RuntimeError("delete failed")
    payload = AcceptArchiveDraftsRequest(generated_question_ids=[draft.id])

    with pytest.raises(RuntimeError, match="delete failed"):
        draft_service.accept_archive_drafts(db, request_id, user_id, payload)

    persist.assert_called_once()
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_second_accept_cannot_create_duplicate(draft_context, monkeypatch):
    db, request_id, user_id, draft, load, _ = draft_context
    load.side_effect = [[draft], []]
    persist = Mock(return_value=[object()])
    monkeypatch.setattr(draft_service, "persist_final_questions", persist)
    payload = AcceptArchiveDraftsRequest(generated_question_ids=[draft.id])

    assert draft_service.accept_archive_drafts(db, request_id, user_id, payload) == 1
    with pytest.raises(HTTPException) as error:
        draft_service.accept_archive_drafts(db, request_id, user_id, payload)

    assert error.value.status_code == 409
    persist.assert_called_once()
    db.commit.assert_called_once()


def test_accept_rejects_mixed_selection_before_writing(draft_context, monkeypatch):
    db, request_id, user_id, draft, load, delete = draft_context
    foreign = SimpleNamespace(id=uuid4(), request_id=uuid4())
    load.return_value = [draft, foreign]
    persist = Mock()
    monkeypatch.setattr(draft_service, "persist_final_questions", persist)
    payload = AcceptArchiveDraftsRequest(generated_question_ids=[draft.id, foreign.id])

    with pytest.raises(HTTPException) as error:
        draft_service.accept_archive_drafts(db, request_id, user_id, payload)

    assert error.value.status_code == 403
    persist.assert_not_called()
    delete.assert_not_called()
    db.commit.assert_not_called()


def test_discard_deletes_only_selected_drafts(draft_context):
    db, request_id, user_id, draft, _, delete = draft_context

    assert draft_service.discard_archive_drafts(db, request_id, user_id, [draft.id]) == 1
    delete.assert_called_once_with(db, request_id, [draft.id])
    db.commit.assert_called_once()


@pytest.mark.parametrize("reason", ["Batch fehlgeschlagen", "Generierung wurde vom Nutzer abgebrochen."])
def test_failed_or_cancelled_job_clears_drafts_before_commit(monkeypatch, reason):
    db, request_id, user_id, job_id = Mock(), uuid4(), uuid4(), uuid4()
    events = Mock()
    events.lock.return_value = True
    events.get_job.return_value = SimpleNamespace(status="running")
    monkeypatch.setattr(draft_service, "lock_question_collection", events.lock)
    monkeypatch.setattr(draft_service, "get_job", events.get_job)
    monkeypatch.setattr(draft_service, "delete_generated_questions_by_request", events.delete)
    monkeypatch.setattr(draft_service, "update_job", events.update)

    draft_service.fail_extension_job(db, request_id, user_id, job_id, error_message=reason)

    assert [call[0] for call in events.mock_calls] == ["lock", "get_job", "delete", "update"]
    events.delete.assert_called_once_with(db, request_id)
    events.update.assert_called_once_with(
        db, job_id, status="failed", stage_label=None, error_message=reason, result_data={},
    )
    db.commit.assert_not_called()


def test_retired_job_cannot_delete_newer_drafts(monkeypatch):
    db = Mock()
    delete = Mock()
    monkeypatch.setattr(draft_service, "lock_question_collection", Mock(return_value=True))
    monkeypatch.setattr(draft_service, "get_job", Mock(return_value=SimpleNamespace(status="failed")))
    monkeypatch.setattr(draft_service, "delete_generated_questions_by_request", delete)

    draft_service.fail_extension_job(db, uuid4(), uuid4(), uuid4(), error_message="Alte Ausführung")

    delete.assert_not_called()
