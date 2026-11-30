from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...models.archive_models import AcceptArchiveDraftsRequest
from ...models.finalization_models import FinalQuestion
from ...models.generate_models import GeneratedQuestion as DraftPreview
from ...models.sql_models import GeneratedQuestion, GenerationRequest, Job
from ...persistence.job_repository import (
    ACTIVE_JOB_STATUSES, find_active_extension_job, get_job, lock_question_collection, update_job,
)
from ...persistence.question_repo import (
    delete_generated_questions_by_ids, delete_generated_questions_by_request,
    get_generated_questions_by_ids, get_generated_questions_by_request,
)
from ..finalization.finalize_service import persist_final_questions


def load_question_collection(
    db: Session, request_id: UUID, user_id: UUID, *, lock: bool = False
) -> GenerationRequest:
    query = db.query(GenerationRequest).filter(GenerationRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    collection = query.first()
    if collection is None or collection.request_type != "questions":
        raise HTTPException(404, "Question collection not found.")
    if collection.user_id != user_id:
        raise HTTPException(403, "Access denied.")
    return collection


def list_archive_drafts(db: Session, request_id: UUID, user_id: UUID) -> list[DraftPreview]:
    try:
        load_question_collection(db, request_id, user_id, lock=True)
        if find_active_extension_job(db, request_id, user_id, include_expired=True):
            return []
        return [
            DraftPreview(
                id=draft.id, question=draft.stem, type=draft.type, difficulty=draft.difficulty,
                choices=draft.choices, correct_index=draft.correct_index,
                correct_indices=draft.correct_indices, answer=draft.answer, rationale=draft.rationale,
            )
            for draft in get_generated_questions_by_request(db, request_id)
        ]
    finally:
        db.rollback()


def _load_selected_drafts(
    db: Session, request_id: UUID, user_id: UUID, ids: list[UUID],
) -> list[GeneratedQuestion]:
    load_question_collection(db, request_id, user_id, lock=True)
    if find_active_extension_job(db, request_id, user_id, include_expired=True):
        raise HTTPException(409, "Question collection has an unfinished extension job.")

    generated = get_generated_questions_by_ids(db, ids)
    if any(draft.request_id != request_id for draft in generated):
        raise HTTPException(403, "A selected draft belongs to another collection.")
    if len(generated) != len(ids):
        raise HTTPException(409, "A selected draft is no longer available.")
    return generated


def _delete_selection(db: Session, request_id: UUID, ids: list[UUID]) -> int:
    deleted = delete_generated_questions_by_ids(db, request_id, ids)
    if deleted != len(ids):
        raise HTTPException(409, "A selected draft is no longer available.")
    return deleted


def accept_archive_drafts(
    db: Session, request_id: UUID, user_id: UUID, payload: AcceptArchiveDraftsRequest,
) -> int:
    try:
        ids = payload.generated_question_ids
        drafts = _load_selected_drafts(db, request_id, user_id, ids)
        edits = {change.generated_question_id: change for change in payload.changes}
        selections = [edits[draft_id] if draft_id in edits else FinalQuestion(
            generated_question_id=draft_id,
        ) for draft_id in ids]
        questions = persist_final_questions(db, drafts, selections, payload.course_ids, user_id)
        _delete_selection(db, request_id, ids)
        db.commit()
        return len(questions)
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "pgcode", None) == "23503" and payload.course_ids:
            raise HTTPException(404, "Course not found") from exc
        raise
    except Exception:
        db.rollback()
        raise


def discard_archive_drafts(
    db: Session, request_id: UUID, user_id: UUID, ids: list[UUID],
) -> int:
    try:
        _load_selected_drafts(db, request_id, user_id, ids)
        discarded = _delete_selection(db, request_id, ids)
        db.commit()
        return discarded
    except Exception:
        db.rollback()
        raise


def fail_extension_job(
    db: Session, request_id: UUID, user_id: UUID, job_id: UUID,
    *, error_message: str, stage_label: str | None = None,
) -> Job | None:
    """Clear drafts and fail the job atomically while it still owns the collection."""
    try:
        collection_exists = lock_question_collection(db, request_id, user_id)
        job = get_job(db, job_id, lock=True)
        if job is None or job.status not in ACTIVE_JOB_STATUSES:
            db.commit()
            return job
        if collection_exists:
            delete_generated_questions_by_request(db, request_id)
        return update_job(
            db, job_id, status="failed", stage_label=stage_label,
            error_message=error_message, result_data={},
        )
    except Exception:
        db.rollback()
        raise
