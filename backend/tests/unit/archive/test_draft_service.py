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


def test_replace_updates_existing_question_preserves_identity_and_courses(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    draft.stem = "Neue Alternativfrage?"
    draft.choices = ["Neu A", "Neu B"]
    draft.correct_index = 1
    draft.rationale = "Neue Begründung"

    course_links = [SimpleNamespace(id=uuid4(), name="Mathematik 1")]
    question = SimpleNamespace(
        id=uuid4(), request_id=request_id, prompt_id=uuid4(),
        type="SCQ", difficulty="easy", stem="Alte Frage?",
        choices=["Alt A", "Alt B"], correct_index=0, correct_indices=None,
        answer=None, rationale="Alt", courses=course_links,
    )
    original_id = question.id
    monkeypatch.setattr(draft_service, "get_question_by_id", Mock(return_value=question))

    returned_request_id, updated = draft_service.replace_archive_question(
        db, question.id, user_id, draft.id,
    )

    assert returned_request_id == request_id
    assert question.id == original_id
    assert question.type == "SCQ"
    assert question.difficulty == "easy"
    assert question.courses is course_links
    assert question.stem == "Neue Alternativfrage?"
    assert question.choices == ["Neu A", "Neu B"]
    assert question.correct_index == 1
    assert question.rationale == "Neue Begründung"
    assert updated.id == original_id
    assert updated.question == "Neue Alternativfrage?"
    db.add.assert_not_called()
    delete.assert_called_once_with(db, request_id, [draft.id])
    db.commit.assert_called_once()


def test_replace_rejects_mismatched_type(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    draft.type = "MCQ"
    question = SimpleNamespace(
        id=uuid4(), request_id=request_id, type="SCQ", difficulty="easy", stem="Alt?",
    )
    monkeypatch.setattr(draft_service, "get_question_by_id", Mock(return_value=question))

    with pytest.raises(HTTPException) as error:
        draft_service.replace_archive_question(db, question.id, user_id, draft.id)

    assert error.value.status_code == 422
    assert question.stem == "Alt?"
    delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_replace_rejects_foreign_collection_draft(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    draft.request_id = uuid4()
    question = SimpleNamespace(
        id=uuid4(), request_id=request_id, type="SCQ", difficulty="easy", stem="Alt?",
    )
    monkeypatch.setattr(draft_service, "get_question_by_id", Mock(return_value=question))

    with pytest.raises(HTTPException) as error:
        draft_service.replace_archive_question(db, question.id, user_id, draft.id)

    assert error.value.status_code == 403
    delete.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_replace_rejects_unknown_question(draft_context, monkeypatch):
    db, _, user_id, draft, _, delete = draft_context
    monkeypatch.setattr(draft_service, "get_question_by_id", Mock(return_value=None))

    with pytest.raises(HTTPException) as error:
        draft_service.replace_archive_question(db, uuid4(), user_id, draft.id)

    assert error.value.status_code == 404
    delete.assert_not_called()
    db.commit.assert_not_called()


def test_replace_rolls_back_if_delete_fails(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, delete = draft_context
    question = SimpleNamespace(
        id=uuid4(), request_id=request_id, prompt_id=uuid4(),
        type="SCQ", difficulty="easy", stem="Alt?",
        choices=["A", "B"], correct_index=0, correct_indices=None, answer=None, rationale=None,
    )
    monkeypatch.setattr(draft_service, "get_question_by_id", Mock(return_value=question))
    delete.side_effect = RuntimeError("delete failed")

    with pytest.raises(RuntimeError, match="delete failed"):
        draft_service.replace_archive_question(db, question.id, user_id, draft.id)

    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_list_archive_drafts_with_target_returns_target_from_latest_job(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, _ = draft_context
    target_id = uuid4()
    monkeypatch.setattr(
        draft_service, "find_latest_extension_job",
        Mock(return_value=SimpleNamespace(request_data={"target_question_id": str(target_id)})),
    )
    monkeypatch.setattr(draft_service, "get_generated_questions_by_request", Mock(return_value=[draft]))
    monkeypatch.setattr(draft_service, "get_questions_by_request_id", Mock(return_value=[]))

    drafts, returned_target = draft_service.list_archive_drafts_with_target(db, request_id, user_id)

    assert len(drafts) == 1
    assert returned_target == target_id
    assert drafts[0].duplicate_of is None
    db.rollback.assert_called_once()


def test_list_archive_drafts_marks_original_duplicate(draft_context, monkeypatch):
    db, request_id, user_id, draft, _, _ = draft_context
    target_id = uuid4()
    draft.stem = "Originalfrage?"
    existing = SimpleNamespace(
        id=target_id, stem="originalfrage", created_at=None,
    )
    monkeypatch.setattr(
        draft_service, "find_latest_extension_job",
        Mock(return_value=SimpleNamespace(request_data={"target_question_id": str(target_id)})),
    )
    monkeypatch.setattr(draft_service, "get_generated_questions_by_request", Mock(return_value=[draft]))
    monkeypatch.setattr(draft_service, "get_questions_by_request_id", Mock(return_value=[existing]))

    drafts, returned_target = draft_service.list_archive_drafts_with_target(db, request_id, user_id)

    assert returned_target == target_id
    assert drafts[0].duplicate_of is not None
    assert drafts[0].duplicate_of.kind == "original"
    assert drafts[0].duplicate_of.id == target_id
